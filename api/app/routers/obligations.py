"""
Registre des obligations réglementaires — version API réelle (rubrique 17).

Toutes les routes filtrent systématiquement par `current_user.institution_id` :
c'est la première brique de l'isolation multi-institutions exigée à la
rubrique 65 du prompt maître.
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..database import get_session
from ..deps import get_current_user
from ..models import AuditLog, Obligation, User
from ..schemas import ObligationCreate, ObligationOut, ObligationUpdate

router = APIRouter(prefix="/obligations", tags=["Conformité réglementaire — Registre des obligations"])


def _log(session: Session, user: User, action: str, detail: str) -> None:
    session.add(
        AuditLog(institution_id=user.institution_id, user_id=user.id, action=action, detail=detail)
    )


@router.get("", response_model=List[ObligationOut])
def list_obligations(
    statut: Optional[str] = None,
    direction: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(Obligation).where(Obligation.institution_id == current_user.institution_id)
    if statut:
        query = query.where(Obligation.statut == statut)
    if direction:
        query = query.where(Obligation.direction == direction)
    return session.exec(query.order_by(Obligation.echeance)).all()


@router.post("", response_model=ObligationOut, status_code=201)
def create_obligation(
    payload: ObligationCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    count = session.exec(
        select(Obligation).where(Obligation.institution_id == current_user.institution_id)
    ).all()
    reference = payload.reference or f"OB-{len(count) + 1:03d}"
    obligation = Obligation(
        institution_id=current_user.institution_id,
        reference=reference,
        texte=payload.texte,
        autorite=payload.autorite,
        article=payload.article,
        direction=payload.direction,
        responsable=payload.responsable,
        echeance=payload.echeance,
        criticite=payload.criticite,
        statut="En analyse",
        regulatory_text_id=payload.regulatory_text_id,
    )
    session.add(obligation)
    _log(session, current_user, "obligation.create", f"Création {reference}")
    session.commit()
    session.refresh(obligation)
    return obligation


@router.patch("/{obligation_id}", response_model=ObligationOut)
def update_obligation(
    obligation_id: int,
    payload: ObligationUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    obligation = session.get(Obligation, obligation_id)
    if not obligation or obligation.institution_id != current_user.institution_id:
        # Le message ne révèle jamais l'existence d'une ressource d'une autre
        # institution (cf. rubrique 65 — isolation testée contre les accès
        # inter-institutions).
        raise HTTPException(status_code=404, detail="Obligation introuvable")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(obligation, field, value)
    obligation.updated_at = datetime.utcnow()
    session.add(obligation)
    _log(session, current_user, "obligation.update", f"Mise à jour {obligation.reference}")
    session.commit()
    session.refresh(obligation)
    return obligation
