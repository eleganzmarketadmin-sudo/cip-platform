"""
Fiches par article (Niveau 2) d'un texte réglementaire — rubrique demandée le
14/12/2026 : "chaque instruction ou reglement doit quand on y clique se
presenter également sous format tableau [...] en donnant la possibilité même
plus tard de modifier et corriger les contenus".

Lecture ouverte à tout utilisateur authentifié (même logique que le pack
réglementaire : donnée de référence partagée, pas une donnée propre à une
institution). Écriture (création/modification/suppression) réservée aux rôles
porteurs de la conformité réglementaire — jamais au rôle `analyste` seul, qui
reste en lecture.
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..database import get_session
from ..deps import get_current_user, require_role
from ..models import AuditLog, RegulatoryArticle, RegulatoryText, User
from ..schemas import RegulatoryArticleCreate, RegulatoryArticleOut, RegulatoryArticleUpdate

router = APIRouter(prefix="/regulatory-articles", tags=["Conformité réglementaire — Fiches par article"])

EDIT_ROLES = ("admin_fonctionnel", "responsable_reglementaire", "admin_technique")


def _log(session: Session, user: User, action: str, detail: str) -> None:
    session.add(AuditLog(institution_id=user.institution_id, user_id=user.id, action=action, detail=detail))


@router.get("", response_model=List[RegulatoryArticleOut])
def list_articles(
    regulatory_text_id: Optional[int] = None,
    sanction_detectee: Optional[bool] = None,
    statut_conformite: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(RegulatoryArticle)
    if regulatory_text_id is not None:
        query = query.where(RegulatoryArticle.regulatory_text_id == regulatory_text_id)
    if sanction_detectee is not None:
        query = query.where(RegulatoryArticle.sanction_detectee == sanction_detectee)
    if statut_conformite:
        query = query.where(RegulatoryArticle.statut_conformite == statut_conformite)
    return session.exec(query.order_by(RegulatoryArticle.regulatory_text_id, RegulatoryArticle.ordre)).all()


@router.get("/{article_id}", response_model=RegulatoryArticleOut)
def get_article(
    article_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    article = session.get(RegulatoryArticle, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article introuvable")
    return article


@router.post("", response_model=RegulatoryArticleOut, status_code=201)
def create_article(
    payload: RegulatoryArticleCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    text = session.get(RegulatoryText, payload.regulatory_text_id)
    if not text:
        raise HTTPException(status_code=404, detail="Texte réglementaire introuvable")
    article = RegulatoryArticle(**payload.model_dump(), modifie_manuellement=True)
    session.add(article)
    text.nb_articles = (text.nb_articles or 0) + 1
    text.updated_at = datetime.utcnow()
    session.add(text)
    _log(session, current_user, "regulatory_article.create", f"Création article {article.numero} (texte #{text.id})")
    session.commit()
    session.refresh(article)
    return article


@router.patch("/{article_id}", response_model=RegulatoryArticleOut)
def update_article(
    article_id: int,
    payload: RegulatoryArticleUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    article = session.get(RegulatoryArticle, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article introuvable")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(article, field, value)
    article.modifie_manuellement = True
    article.updated_at = datetime.utcnow()
    session.add(article)
    _log(session, current_user, "regulatory_article.update", f"Correction article {article.numero} (id={article.id})")
    session.commit()
    session.refresh(article)
    return article


@router.delete("/{article_id}", status_code=204)
def delete_article(
    article_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    article = session.get(RegulatoryArticle, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article introuvable")
    text = session.get(RegulatoryText, article.regulatory_text_id)
    if text and text.nb_articles:
        text.nb_articles = max(0, text.nb_articles - 1)
        session.add(text)
    _log(session, current_user, "regulatory_article.delete", f"Suppression article {article.numero} (id={article_id})")
    session.delete(article)
    session.commit()
    return None
