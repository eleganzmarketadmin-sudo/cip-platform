"""
Authentification et hachage des mots de passe.

Démonstration fonctionnelle d'un socle d'identité propre (JWT + hachage
PBKDF2-SHA256). Pour une exploitation bancaire réelle, la rubrique 68 suggère
d'étudier une solution d'identité éprouvée (Keycloak ou équivalent bancaire)
avec authentification forte / MFA / SSO (rubrique 45) — ce module n'est qu'un
point de départ, pas la solution de production finale.
"""
from datetime import datetime, timedelta
from typing import Optional

import jwt
from passlib.context import CryptContext

from .config import settings

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return pwd_context.verify(password, hashed)


def create_access_token(subject: str, extra: Optional[dict] = None) -> str:
    to_encode = {"sub": subject, **(extra or {})}
    expire = datetime.utcnow() + timedelta(minutes=settings.jwt_expire_minutes)
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
