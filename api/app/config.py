"""
Configuration centrale du backend CIP.

Conformément à la rubrique 57 du prompt maître (architecture unifiée, API First),
ce module isole la configuration du reste du code pour permettre un déploiement
On-Premise, Private Cloud, SaaS ou hybride (rubrique 64) sans modification du code
source — seules les variables d'environnement changent.
"""
import os


def _resolve_database_url() -> str:
    """CIP_DATABASE_URL en priorité ; sinon DATABASE_URL (convention Railway/
    Render, utile pour un déploiement préprod en un clic) ; sinon SQLite local.

    Railway/Render fournissent parfois une URL `postgres://` : SQLAlchemy 2.x /
    psycopg2 attendent `postgresql://` — normalisé ici pour éviter une erreur
    de démarrage silencieuse sur ces plateformes.
    """
    url = os.getenv("CIP_DATABASE_URL") or os.getenv("DATABASE_URL") or "sqlite:///./cip_dev.db"
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class Settings:
    # URL de connexion à la base de données. Par défaut SQLite pour le développement
    # local et les tests ; en production, pointer vers PostgreSQL (cf. docker-compose.yml
    # et rubrique 68 — "Base de données : PostgreSQL").
    database_url: str = _resolve_database_url()

    # Si "true", exécute le jeu de données de démonstration au démarrage —
    # pratique pour un déploiement préprod de test, à désactiver (ou laisser
    # par défaut à false) dès qu'une vraie institution est créée.
    seed_demo_on_startup: bool = os.getenv("CIP_SEED_DEMO", "false").lower() == "true"

    # Secret utilisé pour signer les jetons JWT. DOIT être remplacé par une valeur
    # forte et unique en production (variable d'environnement CIP_JWT_SECRET),
    # jamais codée en dur ni versionnée (cf. rubrique 73 — gestion sécurisée des secrets).
    jwt_secret: str = os.getenv("CIP_JWT_SECRET", "CHANGE_ME_DEV_ONLY_NOT_FOR_PRODUCTION")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = int(os.getenv("CIP_JWT_EXPIRE_MINUTES", "60"))

    # Nom de l'éditeur / produit — personnalisable en White Label (rubrique 66)
    # sans toucher au code source.
    product_name: str = os.getenv("CIP_PRODUCT_NAME", "Compliance Intelligence Platform")

    # Déclenche une fois (au démarrage) l'import du corpus BCC réel déjà extrait
    # (voir app/bulk_import_bcc_loader.py). À désactiver après confirmation du
    # bon déroulement de l'import (cf. logs de démarrage).
    run_bulk_import_bcc: bool = os.getenv("CIP_RUN_BULK_IMPORT_BCC", "false").lower() == "true"
    run_bulk_import_doc_reference: bool = (
        os.getenv("CIP_RUN_BULK_IMPORT_DOCREF", "false").lower() == "true"
    )
    run_bulk_import_regulatory_reports: bool = (
        os.getenv("CIP_RUN_BULK_IMPORT_RAPPORTS", "false").lower() == "true"
    )
    # Déclenche une fois (au démarrage) l'import des PDF sources du pack BCC,
    # commités dans app/data/regulatory_pdf_attachments/ (demande du
    # 15/12/2026 : « joindre le fichier pdf correspondant à chaque texte »).
    # Voir app/regulatory_pdf_attachment_loader.py.
    run_bulk_import_pdf_attachments: bool = (
        os.getenv("CIP_RUN_BULK_IMPORT_PDF_ATTACHMENTS", "false").lower() == "true"
    )


settings = Settings()
