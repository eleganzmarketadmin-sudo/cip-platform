"""Charge, au démarrage (voir main.py, gardé par CIP_RUN_BULK_IMPORT_DOCREF),
le référentiel documentaire de conformité RDC fourni par l'institution le
14/12/2026 (CIP_Referentiel_documentaire_Conformite_RDC.xlsx — 228 lignes
réparties sur les 4 périmètres LBC-FTP / Conformité réglementaire / KYC et
Éthique / Pilotage transversal), converti en JSON par
/tmp/build_doc_reference_payload.py (voir app/data/doc_reference_rdc.json).

Upsert idempotent par (pays, perimetre, code) : ne réécrase jamais une entrée
déjà corrigée par un utilisateur (modifie_manuellement=True) — même logique
de protection que bulk_import_logic.apply_bulk_import pour le pack
réglementaire.
"""
import json
import os

from sqlmodel import Session, select

from .database import engine
from .models import DocReferenceItem
from .reconciliation import canonical_key

DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "doc_reference_rdc.json")


def run() -> None:
    if not os.path.exists(DATA_FILE):
        print("[doc_reference] fichier introuvable :", DATA_FILE)
        return

    with open(DATA_FILE, encoding="utf-8") as f:
        rows = json.load(f)

    created = updated = skipped = 0
    with Session(engine) as session:
        for row in rows:
            existing = session.exec(
                select(DocReferenceItem).where(
                    DocReferenceItem.pays == row["pays"],
                    DocReferenceItem.perimetre == row["perimetre"],
                    DocReferenceItem.code == row["code"],
                )
            ).first()
            if existing:
                if existing.modifie_manuellement:
                    skipped += 1
                    continue
                for field, value in row.items():
                    setattr(existing, field, value)
                existing.cle_canonique = canonical_key(existing.reference_identifiant, existing.referentiel_document)
                session.add(existing)
                updated += 1
            else:
                item = DocReferenceItem(**row)
                item.cle_canonique = canonical_key(item.reference_identifiant, item.referentiel_document)
                session.add(item)
                created += 1
        session.commit()

    print(f"[doc_reference] TERMINÉ : {created} créé(s), {updated} mis à jour, {skipped} ignoré(s) (déjà corrigés)")
