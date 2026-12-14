from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    institution_id: int
    email: str
    full_name: str
    role: str
    is_active: bool


class ObligationCreate(BaseModel):
    reference: Optional[str] = None
    texte: str
    autorite: str
    article: Optional[str] = None
    direction: str
    responsable: Optional[str] = None
    echeance: Optional[str] = None
    criticite: str = "Moyenne"
    regulatory_text_id: Optional[int] = None


class ObligationUpdate(BaseModel):
    statut: Optional[str] = None
    preuve: Optional[str] = None
    responsable: Optional[str] = None
    echeance: Optional[str] = None
    criticite: Optional[str] = None


class ObligationOut(BaseModel):
    id: int
    institution_id: int
    reference: str
    texte: str
    autorite: str
    article: Optional[str]
    direction: str
    responsable: Optional[str]
    echeance: Optional[str]
    criticite: str
    statut: str
    preuve: Optional[str]
    regulatory_text_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime


class AuditLogOut(BaseModel):
    id: int
    user_id: Optional[int]
    action: str
    detail: str
    timestamp: datetime


class RegulatoryTextOut(BaseModel):
    id: int
    pack: str
    reference: str
    titre: str
    type_texte: str
    autorite: str
    date_publication: Optional[str]
    statut: str
    resume: str
    lien_source: Optional[str]
    thematique: str
    verifie_juridiquement: bool
    niveau_confiance: str
    texte_integral_disponible: bool


class RegulatoryTextDependencies(BaseModel):
    """Dépendances d'un texte réglementaire : obligations internes qui en découlent
    (rubrique 17), restreintes à l'institution de l'utilisateur authentifié."""

    texte: RegulatoryTextOut
    obligations: list  # list[ObligationOut], déclaré en list souple pour éviter un cycle d'import
