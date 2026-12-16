"""
Fiches par article/section extraites automatiquement d'un PDF joint à une
entrée de la bibliothèque réglementaire (DocReferenceItem) — demande du
16/12/2026 : « ajouter la possibilité de voir le contenu et/ou articles
extraits comme dans Pack réglementaire RDC ». Même principe que
routers/articles.py pour le pack réglementaire : lecture ouverte à tout
utilisateur authentifié, correction réservée aux rôles habilités de la
bibliothèque réglementaire (doc_reference.EDIT_ROLES).
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..database import get_session
from ..deps import get_current_user, require_role
from ..models import AuditLog, DocReferenceArticle, DocReferenceItem, User
from ..schemas import DocReferenceArticleOut, DocReferenceArticleUpdate
from .doc_reference import EDIT_ROLES

router = APIRouter(prefix="/doc-reference-articles", tags=["Documentation réglementaire — Contenu extrait"])


def _log(session: Session, user: User, action: str, detail: str) -> None:
    session.add(AuditLog(institution_id=user.institution_id, user_id=user.id, action=action, detail=detail))


@router.get("", response_model=List[DocReferenceArticleOut])
def list_doc_reference_articles(
    doc_reference_item_id: Optional[int] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(DocReferenceArticle)
    if doc_reference_item_id is not None:
        query = query.where(DocReferenceArticle.doc_reference_item_id == doc_reference_item_id)
    return session.exec(query.order_by(DocReferenceArticle.doc_reference_item_id, DocReferenceArticle.ordre)).all()


@router.patch("/{article_id}", response_model=DocReferenceArticleOut)
def update_doc_reference_article(
    article_id: int,
    payload: DocReferenceArticleUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    article = session.get(DocReferenceArticle, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article introuvable")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(article, field, value)
    article.modifie_manuellement = True
    from datetime import datetime
    article.updated_at = datetime.utcnow()
    session.add(article)
    _log(session, current_user, "doc_reference_article.update", f"Correction article {article.numero} (id={article.id})")
    session.commit()
    session.refresh(article)
    return article
