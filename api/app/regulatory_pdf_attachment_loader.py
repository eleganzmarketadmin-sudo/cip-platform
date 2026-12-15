"""
Charge, au démarrage (voir main.py, gardé par CIP_RUN_BULK_IMPORT_PDF_ATTACHMENTS),
les PDF sources réels du pack BCC commités dans
app/data/regulatory_pdf_attachments/ — demande du 15/12/2026 :

    « pourriez vous charger ou joindre le fichier pdf correspondant à chaque
    texte et le faire d'abord en accedant au même emplacement local sur la
    machine et joindre les fichier. l'idée étant d'éviter de le faire un à un »

Contexte (pourquoi un commit git + chargeur au démarrage, plutôt qu'un appel
HTTP direct ou un script lancé depuis la machine de l'utilisateur) : ni cette
session ni la machine de l'utilisateur ne peuvent atteindre directement l'API
ou la base de données de production (politique réseau de la session, pas de
shell distant disponible côté utilisateur à ce moment) — seul le mécanisme
déjà utilisé pour bulk_import_bcc_loader.py, doc_reference_loader.py et
regulatory_report_loader.py (fichier committé → lu par le conteneur déjà
déployé à son démarrage) est un vecteur fiable pour faire parvenir des octets
jusqu'à la base réelle.

Correspondance texte ↔ fichier : par égalité EXACTE entre
`RegulatoryText.source_fichier` (déjà renseigné lors de l'import initial du
corpus BCC, voir bulk_import_bcc_loader.py / app/data/bulk_import_bcc/) et le
nom du fichier PDF commité ici — jamais de rapprochement approximatif par
titre ou par contenu (honnêteté réglementaire, rubrique 53). Deux entrées du
corpus référencent un fichier qui avait en réalité été renommé par
l'institution sur son poste ; l'alias ci-dessous est un mapping explicite et
commenté, pas une déduction automatique :

- "Codification des opérations de change - Edition 2024.pdf" (nom attendu par
  le corpus) → "codification_des_operations_de_change_en_reprublique_
  democratique_du_congo_edition_2024 (1).pdf" (nom réel du fichier fourni)
- "tarifs_conditions_2026.pdf" → "tarifs_et_conditions_des_operations_2026.pdf"

Idempotent : si un RegulatoryTextAttachment existe déjà pour un texte avec la
même taille de fichier, il n'est pas réécrit (évite de réécrire ~300 Mo à
chaque redémarrage tant que CIP_RUN_BULK_IMPORT_PDF_ATTACHMENTS reste à true
plus longtemps que nécessaire).
"""
import os

from sqlmodel import Session, select

from .database import engine
from .models import RegulatoryText, RegulatoryTextAttachment

DATA_DIR = os.path.join(os.path.dirname(__file__), "data", "regulatory_pdf_attachments")

# Voir note ci-dessus : correspondance explicite, jamais devinée, pour les 2
# entrées du corpus dont le nom de fichier d'origine a été modifié par
# l'institution après l'extraction initiale du 14/12/2026.
SOURCE_FICHIER_ALIASES = {
    "Codification des opérations de change - Edition 2024.pdf": (
        "codification_des_operations_de_change_en_reprublique_democratique_du_congo_edition_2024 (1).pdf"
    ),
    "tarifs_conditions_2026.pdf": "tarifs_et_conditions_des_operations_2026.pdf",
}


def run() -> None:
    if not os.path.isdir(DATA_DIR):
        print("[regulatory_pdf_attachments] aucun répertoire de PDF trouvé :", DATA_DIR)
        return

    disk_files = {f for f in os.listdir(DATA_DIR) if f.lower().endswith(".pdf")}
    if not disk_files:
        print("[regulatory_pdf_attachments] aucun PDF trouvé dans", DATA_DIR)
        return

    created = updated = skipped_same_size = introuvables = 0

    with Session(engine) as session:
        textes = session.exec(
            select(RegulatoryText).where(RegulatoryText.source_fichier.is_not(None))
        ).all()

        for texte in textes:
            source_fichier = texte.source_fichier
            if not source_fichier or not source_fichier.lower().endswith(".pdf"):
                continue

            nom_disque = SOURCE_FICHIER_ALIASES.get(source_fichier, source_fichier)
            if nom_disque not in disk_files:
                introuvables += 1
                continue

            chemin = os.path.join(DATA_DIR, nom_disque)
            taille = os.path.getsize(chemin)

            existing = session.exec(
                select(RegulatoryTextAttachment).where(
                    RegulatoryTextAttachment.regulatory_text_id == texte.id
                )
            ).first()
            if existing and existing.taille_octets == taille:
                skipped_same_size += 1
                continue

            with open(chemin, "rb") as f:
                contenu = f.read()

            if existing:
                existing.nom_fichier = nom_disque
                existing.content_type = "application/pdf"
                existing.taille_octets = taille
                existing.contenu = contenu
                session.add(existing)
                updated += 1
            else:
                session.add(RegulatoryTextAttachment(
                    regulatory_text_id=texte.id,
                    nom_fichier=nom_disque,
                    content_type="application/pdf",
                    taille_octets=taille,
                    contenu=contenu,
                ))
                created += 1

        session.commit()

    print(
        f"[regulatory_pdf_attachments] TERMINÉ : {created} créé(s), {updated} mis à jour, "
        f"{skipped_same_size} ignoré(s) (déjà présent, taille identique), "
        f"{introuvables} texte(s) avec source_fichier sans PDF correspondant sur disque"
    )
