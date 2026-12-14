"""
Centre d'administration générale de l'éditeur (rubrique 67) — version minimale.

Volontairement séparé des routeurs métier : un administrateur technique de
l'éditeur gère ici la liste des institutions clientes, mais n'obtient par
cette route aucun accès aux obligations, alertes ou journaux d'une banque
(cf. rubrique 67 — "l'administrateur CIP ne doit pas disposer automatiquement
d'un accès aux données confidentielles des clients").
"""
from typing import List

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..database import get_session
from ..deps import require_role
from ..models import Institution, User

router = APIRouter(prefix="/editor/institutions", tags=["Administration éditeur"])


@router.get("", response_model=List[Institution])
def list_institutions(
    session: Session = Depends(get_session),
    _editor_admin: User = Depends(require_role("admin_technique", "admin_fonctionnel")),
):
    return session.exec(select(Institution)).all()
