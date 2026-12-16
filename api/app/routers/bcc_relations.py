"""Relations BCC (rubrique 03 — Conformité réglementaire).

Demande du 16/12/2026 : « développer dans le détail » ce sous-menu — jusque-là
un tableau de démonstration codé en dur dans le prototype (2 lignes fixes).
Propre à chaque institution (comme le registre des obligations) : toutes les
routes filtrent par `current_user.institution_id` (rubrique 65 — isolation
multi-institutions).
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from ..database import get_session
from ..deps import get_current_user, require_role
from ..models import BccCorrespondance, User
from ..schemas import BccCorrespondanceCreate, BccCorrespondanceOut, BccCorrespondanceUpdate

router = APIRouter(prefix="/bcc-relations", tags=["Conformité réglementaire — Relations BCC"])

EDIT_ROLES = (
    "admin_fonctionnel",
    "admin_technique",
    "responsable_reglementaire",
)

VALID_TYPES = ("Requête", "Inspection", "Mise en demeure", "Courrier", "Autre")
VALID_STATUTS = ("En cours", "Répondu", "Conforme", "Non conforme", "Clôturée")


@router.get("", response_model=List[BccCorrespondanceOut])
def list_bcc_relations(
    statut: Optional[str] = None,
    type_correspondance: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(BccCorrespondance).where(BccCorrespondance.institution_id == current_user.institution_id)
    if statut:
        query = query.where(BccCorrespondance.statut == statut)
    if type_correspondance:
        query = query.where(BccCorrespondance.type_correspondance == type_correspondance)
    rows = session.exec(query.order_by(BccCorrespondance.created_at.desc())).all()
    return rows


@router.post("", response_model=BccCorrespondanceOut, status_code=status.HTTP_201_CREATED)
def create_bcc_relation(
    payload: BccCorrespondanceCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    if payload.type_correspondance not in VALID_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Type de correspondance invalide — valeurs possibles : {', '.join(VALID_TYPES)}",
        )
    if payload.statut not in VALID_STATUTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Statut invalide — valeurs possibles : {', '.join(VALID_STATUTS)}",
        )
    item = BccCorrespondance(
        institution_id=current_user.institution_id,
        **payload.model_dump(),
        modifie_manuellement=True,
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.patch("/{item_id}", response_model=BccCorrespondanceOut)
def update_bcc_relation(
    item_id: int,
    payload: BccCorrespondanceUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    item = session.get(BccCorrespondance, item_id)
    if not item or item.institution_id != current_user.institution_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Correspondance BCC introuvable")
    data = payload.model_dump(exclude_unset=True)
    if "type_correspondance" in data and data["type_correspondance"] not in VALID_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Type de correspondance invalide — valeurs possibles : {', '.join(VALID_TYPES)}",
        )
    if "statut" in data and data["statut"] not in VALID_STATUTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Statut invalide — valeurs possibles : {', '.join(VALID_STATUTS)}",
        )
    for field, value in data.items():
        setattr(item, field, value)
    item.modifie_manuellement = True
    item.updated_at = datetime.utcnow()
    session.add(item)
    session.commit()
    session.refresh(item)
    return item
