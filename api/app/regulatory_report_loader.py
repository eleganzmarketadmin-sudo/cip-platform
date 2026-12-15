"""Charge, au démarrage (voir main.py, gardé par CIP_RUN_BULK_IMPORT_RAPPORTS),
le calendrier des rapports réglementaires fourni par l'institution le
15/12/2026 (ListeRapportsReglementaires.xlsx — 90 lignes, feuille "Feuil1"),
converti en JSON par /tmp/rr (voir app/data/regulatory_reports_rdc.json).

Upsert idempotent par `code` (RR-001..RR-090, attribué dans l'ordre du
fichier source) : ne réécrase jamais une entrée déjà corrigée par un
utilisateur (modifie_manuellement=True) — même logique de protection que
doc_reference_loader.py.
"""
import json
import os

from sqlmodel import Session, select

from .database import engine
from .models import RegulatoryReport

DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "regulatory_reports_rdc.json")


def run() -> None:
    if not os.path.exists(DATA_FILE):
        print("[regulatory_reports] fichier introuvable :", DATA_FILE)
        return

    with open(DATA_FILE, encoding="utf-8") as f:
        rows = json.load(f)

    created = updated = skipped = 0
    with Session(engine) as session:
        for row in rows:
            existing = session.exec(
                select(RegulatoryReport).where(RegulatoryReport.code == row["code"])
            ).first()
            if existing:
                if existing.modifie_manuellement:
                    skipped += 1
                    continue
                for field, value in row.items():
                    setattr(existing, field, value)
                session.add(existing)
                updated += 1
            else:
                session.add(RegulatoryReport(**row))
                created += 1
        session.commit()

    print(f"[regulatory_reports] TERMINÉ : {created} créé(s), {updated} mis à jour, {skipped} ignoré(s) (déjà corrigés)")
