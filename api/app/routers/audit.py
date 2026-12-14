from typing import List

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..database import get_session
from ..deps import get_current_user
from ..models import AuditLog, User
from ..schemas import AuditLogOut

router = APIRouter(prefix="/audit", tags=["Journal d'audit"])


@router.get("", response_model=List[AuditLogOut])
def list_audit(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = (
        select(AuditLog)
        .where(AuditLog.institution_id == current_user.institution_id)
        .order_by(AuditLog.timestamp.desc())
        .limit(200)
    )
    return session.exec(query).all()
