from sqlmodel import SQLModel, Session, create_engine
from .config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, echo=False, connect_args=connect_args)


def init_db() -> None:
    """Crée les tables si elles n'existent pas.

    En production, remplacer par un outil de migration versionné (ex. Alembic)
    conformément à la rubrique 57 ("versionnement des schémas et mécanismes de
    migration") — ce raccourci create_all() convient au prototype et au
    développement local, pas à l'exploitation bancaire.
    """
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
