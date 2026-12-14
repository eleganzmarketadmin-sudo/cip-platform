"""
Pack réglementaire RDC — BCC / CENAREF (rubrique 65, demande du 14/12/2026 :
« développer le Pack réglementaire RDC — revue BCC/CENAREF »).

Ce routeur expose en lecture le registre des textes compilés depuis des
sources publiques (voir app/seed.py pour la liste et les liens). Il est
accessible à tout utilisateur authentifié : un pack réglementaire n'est pas
une donnée confidentielle propre à une institution, contrairement au registre
des obligations ou aux dossiers CENAREF.

Rappel impératif (rubrique 53) : ces données sont une AIDE À LA VEILLE, pas
une base juridique certifiée. Le champ `verifie_juridiquement` indique si une
revue humaine sur source primaire (Journal Officiel, bcc.cd, CENAREF) a
confirmé la référence — il reste `false` pour toutes les entrées de ce socle
de démarrage.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..database import get_session
from ..deps import get_current_user
from ..models import Obligation, RegulatoryText, User
from ..schemas import RegulatoryTextDependencies, RegulatoryTextOut

router = APIRouter(prefix="/regulatory-pack", tags=["Conformité réglementaire — Pack réglementaire RDC"])


@router.get("", response_model=List[RegulatoryTextOut])
def list_regulatory_texts(
    thematique: Optional[str] = None,
    statut: Optional[str] = None,
    niveau_confiance: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(RegulatoryText)
    if thematique:
        query = query.where(RegulatoryText.thematique == thematique)
    if statut:
        query = query.where(RegulatoryText.statut == statut)
    if niveau_confiance:
        query = query.where(RegulatoryText.niveau_confiance == niveau_confiance)
    return session.exec(query.order_by(RegulatoryText.date_publication)).all()


@router.get("/textes-manquants", response_model=List[RegulatoryTextOut])
def list_missing_texts(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Textes dont la référence ou le contenu n'a pas pu être confirmé par au
    moins une source fiable lors de la compilation (niveau_confiance
    "non_confirme"), à transmettre manuellement par l'institution si elle
    dispose du texte officiel. Déclarée AVANT /{text_id} : un chemin statique
    doit précéder un chemin paramétré en FastAPI pour ne pas être intercepté."""

    query = select(RegulatoryText).where(RegulatoryText.niveau_confiance == "non_confirme")
    return session.exec(query.order_by(RegulatoryText.reference)).all()


@router.get("/{text_id}", response_model=RegulatoryTextOut)
def get_regulatory_text(
    text_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    text = session.get(RegulatoryText, text_id)
    if not text:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Texte réglementaire introuvable")
    return text


@router.get("/{text_id}/dependances", response_model=RegulatoryTextDependencies)
def get_regulatory_text_dependencies(
    text_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Carte de dépendance texte → obligations internes : montre, pour un texte
    réglementaire donné, les obligations du registre de l'institution courante
    qui en découlent (traçabilité source → obligation, rubrique 17). Les
    obligations restent cloisonnées par institution_id, contrairement au texte
    réglementaire lui-même qui est une donnée de référence partagée."""
    from fastapi import HTTPException

    text = session.get(RegulatoryText, text_id)
    if not text:
        raise HTTPException(status_code=404, detail="Texte réglementaire introuvable")

    obligations = session.exec(
        select(Obligation).where(
            Obligation.regulatory_text_id == text_id,
            Obligation.institution_id == current_user.institution_id,
        )
    ).all()
    # Un dict brut plutôt qu'une instance de RegulatoryTextDependencies : FastAPI
    # applique lui-même la conversion depuis les objets ORM (from_attributes) au
    # moment de valider la réponse contre response_model, alors qu'une
    # construction manuelle de ce schéma depuis des objets ORM échoue (Pydantic
    # exige un dict ou une instance du schéma, pas un objet SQLModel).
    return {"texte": text, "obligations": obligations}
