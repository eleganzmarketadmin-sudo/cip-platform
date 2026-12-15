"""
Registre des obligations réglementaires — version API réelle (rubrique 17).

Toutes les routes filtrent systématiquement par `current_user.institution_id` :
c'est la première brique de l'isolation multi-institutions exigée à la
rubrique 65 du prompt maître.
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlmodel import Session, select

from ..database import get_session
from ..deps import EXPORT_ROLES, get_current_user, require_role
from ..export_utils import build_pdf_table, build_xlsx_table
from ..models import AuditLog, Obligation, ObligationArticleLink, RegulatoryArticle, RegulatoryText, User
from ..schemas import (
    ObligationCreate,
    ObligationOut,
    ObligationSourceArticleOut,
    ObligationUpdate,
)

router = APIRouter(prefix="/obligations", tags=["Conformité réglementaire — Registre des obligations"])


def _log(session: Session, user: User, action: str, detail: str) -> None:
    session.add(
        AuditLog(institution_id=user.institution_id, user_id=user.id, action=action, detail=detail)
    )


def _articles_out(session: Session, obligation_id: int) -> List[ObligationSourceArticleOut]:
    links = session.exec(
        select(ObligationArticleLink).where(ObligationArticleLink.obligation_id == obligation_id)
    ).all()
    out: List[ObligationSourceArticleOut] = []
    for link in links:
        article = session.get(RegulatoryArticle, link.regulatory_article_id)
        if not article:
            continue  # article supprimé depuis — on n'invente pas une fiche manquante
        text = session.get(RegulatoryText, article.regulatory_text_id)
        out.append(ObligationSourceArticleOut(
            id=article.id,
            numero=article.numero,
            titre_section=article.titre_section,
            regulatory_text_id=article.regulatory_text_id,
            texte_reference=text.reference if text else "?",
            texte_titre=text.titre if text else "?",
        ))
    return out


def _out(session: Session, obligation: Obligation) -> ObligationOut:
    data = obligation.model_dump()
    data["articles"] = _articles_out(session, obligation.id)
    return ObligationOut(**data)


@router.get("", response_model=List[ObligationOut])
def list_obligations(
    statut: Optional[str] = None,
    direction: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(Obligation).where(Obligation.institution_id == current_user.institution_id)
    if statut:
        query = query.where(Obligation.statut == statut)
    if direction:
        query = query.where(Obligation.direction == direction)
    rows = session.exec(query.order_by(Obligation.echeance)).all()
    return [_out(session, o) for o in rows]


_OBLIG_EXPORT_HEADERS = ["Réf.", "Obligation", "Autorité", "Direction", "Responsable", "Échéance", "Criticité", "Statut", "Source (texte/articles)"]


def _obligation_export_row(o: ObligationOut) -> list:
    source = "—"
    if o.articles:
        source = o.articles[0].texte_reference + " — Art. " + ", ".join(a.numero for a in o.articles)
    return [o.reference, o.texte, o.autorite, o.direction, o.responsable or "—", o.echeance or "—", o.criticite, o.statut, source]


@router.get("/export.xlsx")
def export_obligations_xlsx(
    statut: Optional[str] = None,
    direction: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EXPORT_ROLES)),
):
    """Demande du 15/12/2026 : « rajouter une option de téléchargement [...]
    étaler aux besoins de notre plateforme » — export du registre des
    obligations, au même format que celui des rapports réglementaires.
    Réservé aux responsables de département et à la direction (même
    demande, complétée le 15/12/2026 : « qu'on peut extraire que par les
    responsables des départements et ou directeur »)."""
    obligations = list_obligations(statut=statut, direction=direction, session=session, current_user=current_user)
    rows = [_obligation_export_row(o) for o in obligations]
    content = build_xlsx_table("Registre des obligations", _OBLIG_EXPORT_HEADERS, rows)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="registre-obligations.xlsx"'},
    )


@router.get("/export.pdf")
def export_obligations_pdf(
    statut: Optional[str] = None,
    direction: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EXPORT_ROLES)),
):
    obligations = list_obligations(statut=statut, direction=direction, session=session, current_user=current_user)
    rows = [_obligation_export_row(o) for o in obligations]
    content = build_pdf_table(
        "Registre des obligations réglementaires",
        f"{len(rows)} obligation(s)",
        _OBLIG_EXPORT_HEADERS, rows,
        generated_note=f"Généré le {datetime.utcnow().strftime('%d/%m/%Y %H:%M')} UTC",
    )
    return Response(
        content=content, media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="registre-obligations.pdf"'},
    )


@router.post("", response_model=ObligationOut, status_code=201)
def create_obligation(
    payload: ObligationCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    count = session.exec(
        select(Obligation).where(Obligation.institution_id == current_user.institution_id)
    ).all()
    reference = payload.reference or f"OB-{len(count) + 1:03d}"

    # Articles sources (demande du 15/12/2026 : « référer 1 ou plusieurs
    # article de ce document comme référence ») — validés avant toute
    # écriture, jamais inventés si l'un d'eux n'existe pas.
    article_ids = payload.article_ids or []
    articles: List[RegulatoryArticle] = []
    for aid in article_ids:
        article = session.get(RegulatoryArticle, aid)
        if not article:
            raise HTTPException(status_code=404, detail=f"Article #{aid} introuvable")
        articles.append(article)

    regulatory_text_id = payload.regulatory_text_id
    if regulatory_text_id is None and articles:
        regulatory_text_id = articles[0].regulatory_text_id

    article_label = payload.article
    if not article_label and articles:
        article_label = "Art. " + ", ".join(a.numero for a in articles)

    obligation = Obligation(
        institution_id=current_user.institution_id,
        reference=reference,
        texte=payload.texte,
        autorite=payload.autorite,
        article=article_label,
        direction=payload.direction,
        responsable=payload.responsable,
        echeance=payload.echeance,
        criticite=payload.criticite,
        statut="En analyse",
        regulatory_text_id=regulatory_text_id,
    )
    session.add(obligation)
    session.flush()  # pour obtenir obligation.id avant de créer les liens

    for article in articles:
        session.add(ObligationArticleLink(obligation_id=obligation.id, regulatory_article_id=article.id))

    detail = f"Création {reference}"
    if articles:
        detail += f" (source : {len(articles)} article(s) du pack réglementaire)"
    _log(session, current_user, "obligation.create", detail)
    session.commit()
    session.refresh(obligation)
    return _out(session, obligation)


@router.patch("/{obligation_id}", response_model=ObligationOut)
def update_obligation(
    obligation_id: int,
    payload: ObligationUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    obligation = session.get(Obligation, obligation_id)
    if not obligation or obligation.institution_id != current_user.institution_id:
        # Le message ne révèle jamais l'existence d'une ressource d'une autre
        # institution (cf. rubrique 65 — isolation testée contre les accès
        # inter-institutions).
        raise HTTPException(status_code=404, detail="Obligation introuvable")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(obligation, field, value)
    obligation.updated_at = datetime.utcnow()
    session.add(obligation)
    _log(session, current_user, "obligation.update", f"Mise à jour {obligation.reference}")
    session.commit()
    session.refresh(obligation)
    return _out(session, obligation)
