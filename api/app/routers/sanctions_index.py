"""Mises à l'index & gels (rubrique 03 — Conformité réglementaire).

Demande du 16/12/2026 : « développer dans le détail » ce sous-menu — jusque-là
un tableau de démonstration codé en dur dans le prototype (1 ligne fixe).
Propre à chaque institution : toutes les routes filtrent par
`current_user.institution_id` (rubrique 65 — isolation multi-institutions).
Aucune donnée client nominative n'est stockée ici (voir models.py) — le champ
`client_concerne` reste un texte libre et discret, de la seule responsabilité
de l'institution.
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from ..database import get_session
from ..deps import get_current_user, require_role
from ..models import SanctionMeasure, User
from ..schemas import SanctionMeasureCreate, SanctionMeasureOut, SanctionMeasureUpdate

router = APIRouter(prefix="/sanctions-index", tags=["Conformité réglementaire — Mises à l'index & gels"])

EDIT_ROLES = (
    "admin_fonctionnel",
    "admin_technique",
    "responsable_reglementaire",
    "responsable_lbcftp",
)

VALID_NATURES = ("Gel judiciaire", "Gel administratif", "Mise à l'index CENAREF", "Sanction internationale (listes GAFI/ONU/UE)")
VALID_STATUTS = ("À exécuter", "En cours d'exécution", "Exécuté — preuve archivée", "Levé")


@router.get("", response_model=List[SanctionMeasureOut])
def list_sanctions(
    statut_execution: Optional[str] = None,
    nature: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(SanctionMeasure).where(SanctionMeasure.institution_id == current_user.institution_id)
    if statut_execution:
        query = query.where(SanctionMeasure.statut_execution == statut_execution)
    if nature:
        query = query.where(SanctionMeasure.nature == nature)
    rows = session.exec(query.order_by(SanctionMeasure.created_at.desc())).all()
    return rows


@router.post("", response_model=SanctionMeasureOut, status_code=status.HTTP_201_CREATED)
def create_sanction(
    payload: SanctionMeasureCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    if payload.nature not in VALID_NATURES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Nature invalide — valeurs possibles : {', '.join(VALID_NATURES)}",
        )
    if payload.statut_execution not in VALID_STATUTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Statut d'exécution invalide — valeurs possibles : {', '.join(VALID_STATUTS)}",
        )
    item = SanctionMeasure(
        institution_id=current_user.institution_id,
        **payload.model_dump(),
        modifie_manuellement=True,
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.patch("/{item_id}", response_model=SanctionMeasureOut)
def update_sanction(
    item_id: int,
    payload: SanctionMeasureUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    item = session.get(SanctionMeasure, item_id)
    if not item or item.institution_id != current_user.institution_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mesure introuvable")
    data = payload.model_dump(exclude_unset=True)
    if "nature" in data and data["nature"] not in VALID_NATURES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Nature invalide — valeurs possibles : {', '.join(VALID_NATURES)}",
        )
    if "statut_execution" in data and data["statut_execution"] not in VALID_STATUTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Statut d'exécution invalide — valeurs possibles : {', '.join(VALID_STATUTS)}",
        )
    for field, value in data.items():
        setattr(item, field, value)
    item.modifie_manuellement = True
    item.updated_at = datetime.utcnow()
    session.add(item)
    session.commit()
    session.refresh(item)
    return item
