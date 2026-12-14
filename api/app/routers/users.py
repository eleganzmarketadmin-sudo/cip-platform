"""Gestion des utilisateurs de l'institution courante (rubrique 24/45).

Volontairement limité : liste des utilisateurs de SA PROPRE institution
(jamais d'une autre — cloisonnement strict par institution_id du porteur du
jeton), et activation/désactivation d'un compte. La création de compte et la
réinitialisation de mot de passe ne sont pas encore implémentées ici (à
ajouter avec un vrai flux d'invitation par e-mail avant toute exploitation
réelle — voir README.md pour l'état d'avancement honnête).
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from ..database import get_session
from ..deps import get_current_user, require_role
from ..models import User
from ..schemas import UserOut

router = APIRouter(prefix="/users", tags=["Utilisateurs"])

ADMIN_ROLES = ("admin_fonctionnel", "admin_technique")


@router.get("", response_model=List[UserOut])
def list_users(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    # Tout utilisateur authentifié peut voir l'annuaire de son institution
    # (utile pour les menus "responsable" ailleurs dans l'application), mais
    # jamais celui d'une autre institution.
    query = (
        select(User)
        .where(User.institution_id == current_user.institution_id)
        .order_by(User.full_name)
    )
    return session.exec(query).all()


@router.patch("/{user_id}/statut", response_model=UserOut)
def toggle_user_active(
    user_id: int,
    is_active: bool,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*ADMIN_ROLES)),
):
    user = session.get(User, user_id)
    if not user or user.institution_id != current_user.institution_id:
        # 404 générique : ne jamais confirmer l'existence d'un compte d'une
        # autre institution.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Utilisateur introuvable")
    if user.id == current_user.id and not is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Impossible de désactiver son propre compte",
        )
    user.is_active = is_active
    session.add(user)
    session.commit()
    session.refresh(user)
    return user
