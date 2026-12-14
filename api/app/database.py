from sqlalchemy import inspect, text

from sqlmodel import SQLModel, Session, create_engine
from .config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, echo=False, connect_args=connect_args)


def _add_missing_columns() -> None:
    """Ajoute les colonnes manquantes sur des tables déjà existantes.

    `create_all()` (ci-dessous) ne crée QUE les tables absentes : si une table
    existe déjà (ex. regulatorytext, créée lors d'un déploiement antérieur) et
    que le modèle Python a gagné un champ depuis, la colonne correspondante
    n'apparaît jamais en base, ce qui provoque un plantage au premier SELECT la
    référençant (vécu le 14/12/2026 avec niveau_confiance / texte_integral_disponible).

    Ce correctif générique couvre ce cas précis (ajout de colonne simple, avec
    valeur par défaut scalaire) — PAS un remplacement d'un outil de migration
    versionné (Alembic), qui reste la bonne solution avant toute exploitation
    bancaire réelle (rubrique 57). Ne gère ni suppression de colonne, ni
    changement de type, ni contrainte complexe.
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table in SQLModel.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue  # table neuve : create_all() s'en charge
            existing_columns = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing_columns:
                    continue
                col_type = column.type.compile(dialect=engine.dialect)
                ddl = f"ALTER TABLE {table.name} ADD COLUMN {column.name} {col_type}"
                default = column.default.arg if column.default is not None else None
                if isinstance(default, bool):
                    ddl += f" DEFAULT {'TRUE' if default else 'FALSE'}"
                elif isinstance(default, (int, float)):
                    ddl += f" DEFAULT {default}"
                elif isinstance(default, str):
                    ddl += f" DEFAULT '{default}'"
                conn.execute(text(ddl))
                print(f"[migration] colonne ajoutée : {table.name}.{column.name}")


def init_db() -> None:
    """Crée les tables si elles n'existent pas, puis ajoute les colonnes
    manquantes sur les tables déjà existantes (voir _add_missing_columns).

    En production, remplacer par un outil de migration versionné (ex. Alembic)
    conformément à la rubrique 57 ("versionnement des schémas et mécanismes de
    migration") — ce raccourci convient au prototype et au développement
    local, pas à l'exploitation bancaire.
    """
    SQLModel.metadata.create_all(engine)
    _add_missing_columns()


def get_session():
    with Session(engine) as session:
        yield session
