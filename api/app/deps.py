from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session, select

from .database import get_session
from .models import User
from .security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme), session: Session = Depends(get_session)
) -> User:
    """Résout l'utilisateur courant à partir du jeton JWT.

    Rubrique 65 (isolation multi-institutions) : chaque routeur métier filtre
    systématiquement ses requêtes par `current_user.institution_id` — jamais
    par un identifiant d'institution transmis librement par le client.
    """
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Identifiants invalides ou expirés",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        user_id = int(payload.get("sub"))
    except Exception:
        raise credentials_error

    user = session.get(User, user_id)
    if not user or not user.is_active:
        raise credentials_error
    return user


# Rôles autorisés à extraire (télécharger) les tableaux/rapports de la
# plateforme en Excel/PDF (demande du 15/12/2026 : « regrouper [les exports]
# sous un menu dédié [...] qu'on peut extraire que par les responsables des
# départements et ou directeur »). admin_fonctionnel porte le rôle de
# direction (voir le compte de démonstration "Directeur de la Conformité").
EXPORT_ROLES = (
    "admin_fonctionnel",
    "responsable_reglementaire",
    "responsable_lbcftp",
    "responsable_kyc",
)


def require_role(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Rôle insuffisant pour cette action",
            )
        return user

    return checker
