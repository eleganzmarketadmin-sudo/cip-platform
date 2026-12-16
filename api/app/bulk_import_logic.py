"""
Logique partagée d'import/mise à jour en masse du pack réglementaire, utilisée
à la fois par la route HTTP POST /admin/bulk-import (routers/bulk_import.py,
pour un appel ponctuel depuis l'extérieur) et par le hook de démarrage
(main.py, pour charger automatiquement le corpus BCC déjà extrait depuis
app/data/bulk_import_bcc/ — voir ce dossier). Centralisée ici pour n'avoir
qu'une seule implémentation de l'upsert (pack, reference), avec sa règle de
non-écrasement des corrections manuelles déjà apportées.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from sqlmodel import Session, select

from .models import AuditLog, RegulatoryArticle, RegulatoryText
from .reconciliation import canonical_key


@dataclass
class BulkImportCounts:
    textes_crees: int = 0
    textes_mis_a_jour: int = 0
    textes_ignores_modifies_manuellement: int = 0
    articles_importes: int = 0


def apply_bulk_import(
    session: Session,
    textes: Iterable[dict],
    institution_id: int | None = None,
    user_id: int | None = None,
    audit_detail_prefix: str = "bulk_import",
) -> BulkImportCounts:
    counts = BulkImportCounts()

    for item in textes:
        pack = item.get("pack", "CIP-REGPACK-CD-BCC-PRIMAIRE-1.0")
        reference = item["reference"]
        articles_in = item.get("articles", [])

        existing = session.exec(
            select(RegulatoryText).where(RegulatoryText.pack == pack, RegulatoryText.reference == reference)
        ).first()

        if existing and existing.modifie_manuellement:
            counts.textes_ignores_modifies_manuellement += 1
            continue

        if existing:
            text = existing
            for field in ("titre", "type_texte", "autorite", "date_publication", "resume",
                          "thematique", "source_fichier", "version_document",
                          "qualite_extraction", "doublon_note", "niveau_confiance"):
                if field in item:
                    setattr(text, field, item[field])
            text.cle_canonique = canonical_key(text.reference, text.titre)
            text.updated_at = datetime.utcnow()
            session.add(text)
            old_articles = session.exec(
                select(RegulatoryArticle).where(RegulatoryArticle.regulatory_text_id == text.id)
            ).all()
            preserved_numeros = {a.numero for a in old_articles if a.modifie_manuellement}
            for a in old_articles:
                if not a.modifie_manuellement:
                    session.delete(a)
            counts.textes_mis_a_jour += 1
        else:
            text = RegulatoryText(
                pack=pack,
                reference=reference,
                titre=item.get("titre", reference),
                type_texte=item.get("type_texte", "Instruction"),
                autorite=item.get("autorite", "BCC"),
                date_publication=item.get("date_publication"),
                statut="actif",
                resume=item.get("resume", ""),
                thematique=item.get("thematique", "À classer manuellement"),
                verifie_juridiquement=False,
                niveau_confiance=item.get("niveau_confiance", "source_unique"),
                texte_integral_disponible=False,
                source_fichier=item.get("source_fichier"),
                version_document=item.get("version_document"),
                qualite_extraction=item.get("qualite_extraction", "ok"),
                doublon_note=item.get("doublon_note"),
                cle_canonique=canonical_key(reference, item.get("titre", reference)),
            )
            session.add(text)
            session.flush()
            preserved_numeros = set()
            counts.textes_crees += 1

        for i, art in enumerate(articles_in):
            if art.get("numero") in preserved_numeros:
                continue
            session.add(RegulatoryArticle(
                regulatory_text_id=text.id,
                kind=art.get("kind", "article"),
                numero=art.get("numero", "?"),
                titre_section=art.get("titre_section"),
                contenu=art.get("contenu", ""),
                sanction_detectee=art.get("sanction_detectee", False),
                montant_sanction=art.get("montant_sanction"),
                ordre=i,
            ))
            counts.articles_importes += 1

        text.nb_articles = len(articles_in)
        text.texte_integral_disponible = bool(articles_in)
        session.add(text)

    if institution_id is not None:
        session.add(AuditLog(
            institution_id=institution_id,
            user_id=user_id,
            action=f"{audit_detail_prefix}.regulatory_corpus",
            detail=(
                f"Import corpus : {counts.textes_crees} créés, {counts.textes_mis_a_jour} mis à jour, "
                f"{counts.textes_ignores_modifies_manuellement} ignorés (modifiés manuellement), "
                f"{counts.articles_importes} articles"
            ),
        ))
    session.commit()
    return counts
