"""
Charge, au démarrage (voir main.py, gardé par CIP_RUN_BULK_IMPORT_BCC), le
corpus BCC réel déjà extrait manuellement le 14/12/2026 à partir des 105 PDF
fournis par l'institution (voir app/data/bulk_import_bcc/*.json — 149 textes
réglementaires, ~3133 articles/sections, générés par /tmp/build_bulk_payload.py
dans la session d'extraction, à partir de : final_rows.json [répertoire
thématique], ~85 fichiers articles_*.json [fiches par article],
codification_change_chapitres.json, tarifs_par_sous_section.json et
tarifs_sanctions_mentions.json).

Ce module ne fait qu'orchestrer la lecture des fichiers + l'appel à
bulk_import_logic.apply_bulk_import (même logique que la route HTTP
POST /admin/bulk-import, upsert idempotent, ne réécrase jamais une correction
manuelle).
"""
import glob
import json
import os

from sqlmodel import Session

from .bulk_import_logic import apply_bulk_import
from .database import engine

DATA_DIR = os.path.join(os.path.dirname(__file__), "data", "bulk_import_bcc")


def run() -> None:
    files = sorted(glob.glob(os.path.join(DATA_DIR, "batch_*.json")))
    if not files:
        print("[bulk_import_bcc] aucun fichier de lot trouvé dans", DATA_DIR)
        return

    total_created = total_updated = total_skipped = total_articles = 0
    with Session(engine) as session:
        for fn in files:
            with open(fn, encoding="utf-8") as f:
                payload = json.load(f)
            counts = apply_bulk_import(session, payload["textes"])
            total_created += counts.textes_crees
            total_updated += counts.textes_mis_a_jour
            total_skipped += counts.textes_ignores_modifies_manuellement
            total_articles += counts.articles_importes
            print(
                f"[bulk_import_bcc] {os.path.basename(fn)} : "
                f"{counts.textes_crees} créés, {counts.textes_mis_a_jour} mis à jour, "
                f"{counts.textes_ignores_modifies_manuellement} ignorés, "
                f"{counts.articles_importes} articles"
            )

    print(
        f"[bulk_import_bcc] TERMINÉ : {total_created} texte(s) créé(s), {total_updated} mis à jour, "
        f"{total_skipped} ignoré(s) (déjà modifiés manuellement), {total_articles} article(s)/section(s) au total"
    )
