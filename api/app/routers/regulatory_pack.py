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
from ..models import RegulatoryText, User
from ..schemas import RegulatoryTextOut

router = APIRouter(prefix="/regulatory-pack", tags=["Conformité réglementaire — Pack réglementaire RDC"])


@router.get("", response_model=List[RegulatoryTextOut])
def list_regulatory_texts(
    thematique: Optional[str] = None,
    statut: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(RegulatoryText)
    if thematique:
        query = query.where(RegulatoryText.thematique == thematique)
    if statut:
        query = query.where(RegulatoryText.statut == statut)
    return session.exec(query.order_by(RegulatoryText.date_publication)).all()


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
