"""
Sections (article/chapitre/page) extraites automatiquement d'un PDF joint à
une entrée de veille réglementaire — demande du 16/12/2026 : « scanner le
document ou l'attacher et l'outil extrait le contenu [...] et le regroupe
article par article ou chapitre par chapitre ou page par page suivant la
complexité de chaque fichier ». Même principe que doc_reference_articles.py :
lecture ouverte à tout utilisateur authentifié, correction réservée aux rôles
habilités de la veille réglementaire (regulatory_watch.EDIT_ROLES).
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..database import get_session
from ..deps import get_current_user, require_role
from ..models import AuditLog, RegulatoryWatchArticle, User
from ..schemas import RegulatoryWatchArticleOut, RegulatoryWatchArticleUpdate
from .regulatory_watch import EDIT_ROLES

router = APIRouter(prefix="/regulatory-watch-articles", tags=["Conformité réglementaire — Veille réglementaire (contenu extrait)"])


def _log(session: Session, user: User, action: str, detail: str) -> None:
    session.add(AuditLog(institution_id=user.institution_id, user_id=user.id, action=action, detail=detail))


@router.get("", response_model=List[RegulatoryWatchArticleOut])
def list_watch_articles(
    regulatory_watch_item_id: Optional[int] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(RegulatoryWatchArticle)
    if regulatory_watch_item_id is not None:
        query = query.where(RegulatoryWatchArticle.regulatory_watch_item_id == regulatory_watch_item_id)
    return session.exec(query.order_by(RegulatoryWatchArticle.regulatory_watch_item_id, RegulatoryWatchArticle.ordre)).all()


@router.patch("/{article_id}", response_model=RegulatoryWatchArticleOut)
def update_watch_article(
    article_id: int,
    payload: RegulatoryWatchArticleUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    article = session.get(RegulatoryWatchArticle, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Section introuvable")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(article, field, value)
    article.modifie_manuellement = True
    article.updated_at = datetime.utcnow()
    session.add(article)
    _log(session, current_user, "regulatory_watch_article.update", f"Correction section {article.numero} (id={article.id})")
    session.commit()
    session.refresh(article)
    return article
