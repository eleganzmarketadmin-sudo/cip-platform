"""
Import en masse du corpus BCC déjà extrait manuellement le 14/12/2026
(105 PDF sources, répertoire thématique Niveau 1 + fiches par article Niveau 2
+ tarifs/sanctions Niveau 3 + codification du change 2024 par chapitre),
demandé explicitement par l'utilisateur : "Merci de passer à la plateforme
pousser tout en donnant la possibilité même plus tard de modifier et corriger
les contenus."

Route en écriture réservée aux rôles porteurs de la conformité réglementaire.
Upsert par (pack, reference) : un réimport ne duplique jamais un texte déjà
poussé — il met à jour ses champs et REMPLACE ses articles (la source de
vérité est ce bulk import, jusqu'à la première correction manuelle d'un
utilisateur, repérée par `modifie_manuellement=True` et alors jamais écrasée).
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session, select

from ..database import get_session
from ..deps import require_role
from ..models import AuditLog, RegulatoryArticle, RegulatoryText, User

router = APIRouter(prefix="/admin/bulk-import", tags=["Administration — Import en masse"])

EDIT_ROLES = ("admin_fonctionnel", "responsable_reglementaire", "admin_technique")


class BulkArticleIn(BaseModel):
    kind: str = "article"
    numero: str
    titre_section: Optional[str] = None
    contenu: str
    sanction_detectee: bool = False
    montant_sanction: Optional[str] = None


class BulkTextIn(BaseModel):
    pack: str = "CIP-REGPACK-CD-BCC-PRIMAIRE-1.0"
    reference: str
    titre: str
    type_texte: str = "Instruction"
    autorite: str = "BCC"
    date_publication: Optional[str] = None
    resume: str = ""
    thematique: str = "À classer manuellement"
    source_fichier: Optional[str] = None
    version_document: Optional[str] = None
    qualite_extraction: str = "ok"
    doublon_note: Optional[str] = None
    niveau_confiance: str = "source_unique"
    articles: List[BulkArticleIn] = []


class BulkImportRequest(BaseModel):
    textes: List[BulkTextIn]


class BulkImportResult(BaseModel):
    textes_crees: int
    textes_mis_a_jour: int
    textes_ignores_modifies_manuellement: int
    articles_importes: int


@router.post("", response_model=BulkImportResult)
def bulk_import(
    payload: BulkImportRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    created = updated = skipped = total_articles = 0

    for item in payload.textes:
        existing = session.exec(
            select(RegulatoryText).where(
                RegulatoryText.pack == item.pack, RegulatoryText.reference == item.reference
            )
        ).first()

        if existing and existing.modifie_manuellement:
            # Une correction humaine a déjà été apportée sur ce texte : le bulk
            # import ne l'écrase JAMAIS (rubrique 53 — ne jamais remplacer
            # silencieusement une correction manuelle par une donnée
            # automatique, même ré-extraite).
            skipped += 1
            continue

        if existing:
            text = existing
            for field in ("titre", "type_texte", "autorite", "date_publication", "resume",
                          "thematique", "source_fichier", "version_document",
                          "qualite_extraction", "doublon_note", "niveau_confiance"):
                setattr(text, field, getattr(item, field))
            text.updated_at = datetime.utcnow()
            session.add(text)
            # Articles ré-importés : on repart propre, sauf les articles déjà
            # corrigés manuellement, qu'on préserve.
            old_articles = session.exec(
                select(RegulatoryArticle).where(RegulatoryArticle.regulatory_text_id == text.id)
            ).all()
            preserved_numeros = {a.numero for a in old_articles if a.modifie_manuellement}
            for a in old_articles:
                if not a.modifie_manuellement:
                    session.delete(a)
            updated += 1
        else:
            text = RegulatoryText(
                pack=item.pack,
                reference=item.reference,
                titre=item.titre,
                type_texte=item.type_texte,
                autorite=item.autorite,
                date_publication=item.date_publication,
                statut="actif",
                resume=item.resume,
                thematique=item.thematique,
                verifie_juridiquement=False,
                niveau_confiance=item.niveau_confiance,
                texte_integral_disponible=False,
                source_fichier=item.source_fichier,
                version_document=item.version_document,
                qualite_extraction=item.qualite_extraction,
                doublon_note=item.doublon_note,
            )
            session.add(text)
            session.flush()
            preserved_numeros = set()
            created += 1

        for i, art in enumerate(item.articles):
            if art.numero in preserved_numeros:
                continue
            session.add(RegulatoryArticle(
                regulatory_text_id=text.id,
                kind=art.kind,
                numero=art.numero,
                titre_section=art.titre_section,
                contenu=art.contenu,
                sanction_detectee=art.sanction_detectee,
                montant_sanction=art.montant_sanction,
                ordre=i,
            ))
            total_articles += 1

        text.nb_articles = len(item.articles)
        text.texte_integral_disponible = bool(item.articles) or bool(item.qualite_extraction == "ok")
        session.add(text)

    session.add(AuditLog(
        institution_id=current_user.institution_id,
        user_id=current_user.id,
        action="bulk_import.regulatory_corpus",
        detail=f"Import corpus BCC : {created} créés, {updated} mis à jour, {skipped} ignorés (modifiés manuellement), {total_articles} articles",
    ))
    session.commit()

    return BulkImportResult(
        textes_crees=created,
        textes_mis_a_jour=updated,
        textes_ignores_modifies_manuellement=skipped,
        articles_importes=total_articles,
    )
