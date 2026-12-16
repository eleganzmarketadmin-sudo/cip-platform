"""Veille réglementaire (rubrique 03 — Conformité réglementaire).

Demande du 16/12/2026 : « développer dans le détail » ce sous-menu — jusque-là
un simple tableau de démonstration codé en dur dans le prototype
(REGWATCH_SEED). Donnée de référence PARTAGÉE entre institutions (comme le
pack réglementaire et la bibliothèque documentaire) : lecture ouverte à tout
utilisateur authentifié, édition réservée aux rôles métier concernés.
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from ..database import get_session
from ..deps import get_current_user, require_role
from ..models import RegulatoryWatchItem, User
from ..schemas import RegulatoryWatchItemCreate, RegulatoryWatchItemOut, RegulatoryWatchItemUpdate

router = APIRouter(prefix="/regulatory-watch", tags=["Conformité réglementaire — Veille réglementaire"])

EDIT_ROLES = (
    "admin_fonctionnel",
    "admin_technique",
    "responsable_reglementaire",
    "responsable_lbcftp",
    "responsable_kyc",
)

VALID_STATUTS_SUIVI = (
    "À analyser",
    "Analysé — sans impact",
    "Suivi en cours",
    "Intégré au registre des obligations",
)


@router.get("", response_model=List[RegulatoryWatchItemOut])
def list_watch_items(
    statut_suivi: Optional[str] = None,
    source: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(RegulatoryWatchItem)
    if statut_suivi:
        query = query.where(RegulatoryWatchItem.statut_suivi == statut_suivi)
    if source:
        query = query.where(RegulatoryWatchItem.source == source)
    rows = session.exec(query.order_by(RegulatoryWatchItem.date.desc())).all()
    return rows


@router.post("", response_model=RegulatoryWatchItemOut, status_code=status.HTTP_201_CREATED)
def create_watch_item(
    payload: RegulatoryWatchItemCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    if payload.statut_suivi not in VALID_STATUTS_SUIVI:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Statut de suivi invalide — valeurs possibles : {', '.join(VALID_STATUTS_SUIVI)}",
        )
    item = RegulatoryWatchItem(**payload.model_dump(), modifie_manuellement=True)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.patch("/{item_id}", response_model=RegulatoryWatchItemOut)
def update_watch_item(
    item_id: int,
    payload: RegulatoryWatchItemUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    item = session.get(RegulatoryWatchItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrée de veille réglementaire introuvable")
    data = payload.model_dump(exclude_unset=True)
    if "statut_suivi" in data and data["statut_suivi"] not in VALID_STATUTS_SUIVI:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Statut de suivi invalide — valeurs possibles : {', '.join(VALID_STATUTS_SUIVI)}",
        )
    for field, value in data.items():
        setattr(item, field, value)
    item.modifie_manuellement = True
    item.updated_at = datetime.utcnow()
    session.add(item)
    session.commit()
    session.refresh(item)
    return item
