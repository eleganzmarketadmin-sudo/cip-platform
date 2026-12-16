"""Veille réglementaire (rubrique 03 — Conformité réglementaire).

Demande du 16/12/2026 : « développer dans le détail » ce sous-menu — jusque-là
un simple tableau de démonstration codé en dur dans le prototype
(REGWATCH_SEED). Donnée de référence PARTAGÉE entre institutions (comme le
pack réglementaire et la bibliothèque documentaire) : lecture ouverte à tout
utilisateur authentifié, édition réservée aux rôles métier concernés.
"""
import os
import tempfile
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlmodel import Session, select

from .. import ingestion
from ..database import get_session
from ..deps import get_current_user, require_role
from ..models import RegulatoryWatchArticle, RegulatoryWatchAttachment, RegulatoryWatchItem, User
from ..reconciliation import canonical_key
from ..schemas import (
    RegulatoryWatchAttachmentOut,
    RegulatoryWatchItemCreate,
    RegulatoryWatchItemOut,
    RegulatoryWatchItemUpdate,
)

router = APIRouter(prefix="/regulatory-watch", tags=["Conformité réglementaire — Veille réglementaire"])

# Pièces jointes : mêmes limites que la bibliothèque réglementaire (voir
# doc_reference.py) — pas d'espace de stockage objet provisionné pour ce
# prototype, le binaire est stocké en base.
ATTACHMENT_MAX_BYTES = 15 * 1024 * 1024  # 15 Mo
ATTACHMENT_ALLOWED_EXTENSIONS = (".pdf", ".doc", ".docx", ".png", ".jpg", ".jpeg")

EDIT_ROLES = (
    "admin_fonctionnel",
    "admin_technique",
    "responsable_reglementaire",
    "responsable_lbcftp",
    "responsable_kyc",
)

VALID_STATUTS_SUIVI = (
    "À analyser",
    "Analysé — sans impact",
    "Suivi en cours",
    "Intégré au registre des obligations",
)


@router.get("", response_model=List[RegulatoryWatchItemOut])
def list_watch_items(
    statut_suivi: Optional[str] = None,
    source: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(RegulatoryWatchItem)
    if statut_suivi:
        query = query.where(RegulatoryWatchItem.statut_suivi == statut_suivi)
    if source:
        query = query.where(RegulatoryWatchItem.source == source)
    rows = session.exec(query.order_by(RegulatoryWatchItem.date.desc())).all()
    return rows


@router.post("", response_model=RegulatoryWatchItemOut, status_code=status.HTTP_201_CREATED)
def create_watch_item(
    payload: RegulatoryWatchItemCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    if payload.statut_suivi not in VALID_STATUTS_SUIVI:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Statut de suivi invalide — valeurs possibles : {', '.join(VALID_STATUTS_SUIVI)}",
        )
    item = RegulatoryWatchItem(
        **payload.model_dump(), modifie_manuellement=True,
        cle_canonique=canonical_key(payload.source, payload.titre),
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.get("/{item_id}", response_model=RegulatoryWatchItemOut)
def get_watch_item(
    item_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Lecture d'une seule entrée — utilisé pour rafraîchir l'état d'extraction
    après l'ajout d'un PDF, sans recharger toute la liste de veille."""
    item = session.get(RegulatoryWatchItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrée de veille réglementaire introuvable")
    return item


@router.patch("/{item_id}", response_model=RegulatoryWatchItemOut)
def update_watch_item(
    item_id: int,
    payload: RegulatoryWatchItemUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    item = session.get(RegulatoryWatchItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrée de veille réglementaire introuvable")
    data = payload.model_dump(exclude_unset=True)
    if "statut_suivi" in data and data["statut_suivi"] not in VALID_STATUTS_SUIVI:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Statut de suivi invalide — valeurs possibles : {', '.join(VALID_STATUTS_SUIVI)}",
        )
    for field, value in data.items():
        setattr(item, field, value)
    if "titre" in data or "source" in data:
        item.cle_canonique = canonical_key(item.source, item.titre)
    item.modifie_manuellement = True
    item.updated_at = datetime.utcnow()
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


# ---------------------------------------------------------------------------
# Pièces jointes (demande du 16/12/2026 : « ajouter les options de scanner le
# document ou l'attacher » — beaucoup d'institutions n'ont pas d'infrastructure
# de veille automatisée). Dès qu'un PDF est joint, le même pipeline
# d'extraction que le pack réglementaire / la bibliothèque documentaire
# (app/ingestion.py) est lancé automatiquement, avec un découpage qui
# s'adapte à la structure détectée (article, à défaut chapitre, à défaut
# page) et un extrait automatique du texte.
# ---------------------------------------------------------------------------

@router.get("/{item_id}/attachments", response_model=List[RegulatoryWatchAttachmentOut])
def list_watch_attachments(
    item_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    item = session.get(RegulatoryWatchItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrée de veille réglementaire introuvable")
    rows = session.exec(
        select(RegulatoryWatchAttachment)
        .where(RegulatoryWatchAttachment.regulatory_watch_item_id == item_id)
        .order_by(RegulatoryWatchAttachment.created_at.desc())
    ).all()
    return rows


@router.post("/{item_id}/attachments", response_model=RegulatoryWatchAttachmentOut, status_code=status.HTTP_201_CREATED)
async def add_watch_attachment(
    item_id: int,
    libelle: Optional[str] = Form(None),
    url: Optional[str] = Form(None),
    fichier: Optional[UploadFile] = File(None),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    """Un seul des deux doit être fourni : soit `fichier` (PDF/Word/image),
    soit `url` (lien externe). Rien n'est inventé ni déduit."""
    item = session.get(RegulatoryWatchItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrée de veille réglementaire introuvable")

    has_fichier = fichier is not None and fichier.filename
    has_url = bool(url and url.strip())
    if has_fichier and has_url:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Choisir soit un fichier, soit une URL — pas les deux à la fois")
    if not has_fichier and not has_url:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Un fichier ou une URL est requis")

    if has_url:
        url = url.strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="L'URL doit commencer par http:// ou https://")
        attachment = RegulatoryWatchAttachment(
            regulatory_watch_item_id=item_id,
            kind="lien",
            url=url,
            libelle=(libelle or "").strip() or None,
            ajoute_par=current_user.full_name,
        )
    else:
        nom = fichier.filename
        ext = ("." + nom.rsplit(".", 1)[-1].lower()) if "." in nom else ""
        if ext not in ATTACHMENT_ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Type de fichier non pris en charge ({ext or 'sans extension'}) — formats acceptés : {', '.join(ATTACHMENT_ALLOWED_EXTENSIONS)}",
            )
        contenu = await fichier.read()
        if len(contenu) > ATTACHMENT_MAX_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Fichier trop volumineux (max {ATTACHMENT_MAX_BYTES // (1024*1024)} Mo)",
            )
        attachment = RegulatoryWatchAttachment(
            regulatory_watch_item_id=item_id,
            kind="fichier",
            nom_fichier=nom,
            content_type=fichier.content_type,
            taille_octets=len(contenu),
            contenu=contenu,
            libelle=(libelle or "").strip() or None,
            ajoute_par=current_user.full_name,
        )
    session.add(attachment)
    session.commit()
    session.refresh(attachment)

    if attachment.kind == "fichier" and (attachment.nom_fichier or "").lower().endswith(".pdf"):
        _extract_watch_content(session, item, attachment)

    return attachment


def _extract_watch_content(
    session: Session, item: RegulatoryWatchItem, attachment: RegulatoryWatchAttachment
) -> None:
    """Lance le pipeline d'ingestion (app/ingestion.py) sur le PDF qui vient
    d'être joint. Les sections déjà corrigées manuellement sont préservées —
    jamais écrasées par un nouveau PDF joint (même règle que pour le pack
    réglementaire et la bibliothèque documentaire)."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(attachment.contenu or b"")
        tmp_path = tmp.name
    try:
        result = ingestion.run_ingestion_pipeline(tmp_path, attachment.nom_fichier or "document.pdf")
    finally:
        os.unlink(tmp_path)

    existing = session.exec(
        select(RegulatoryWatchArticle).where(RegulatoryWatchArticle.regulatory_watch_item_id == item.id)
    ).all()
    preserved_numeros = {a.numero for a in existing if a.modifie_manuellement}
    for a in existing:
        if not a.modifie_manuellement:
            session.delete(a)

    nb_total = len(preserved_numeros)
    for i, art in enumerate(result.articles):
        if art.get("numero") in preserved_numeros:
            continue
        session.add(RegulatoryWatchArticle(
            regulatory_watch_item_id=item.id,
            kind=result.type_decoupage if result.type_decoupage != "aucun" else art.get("kind", "article"),
            numero=art.get("numero", "?"),
            titre_section=art.get("titre_section"),
            contenu=art.get("contenu", ""),
            sanction_detectee=art.get("sanction_detectee", False),
            montant_sanction=art.get("montant_sanction"),
            ordre=i,
        ))
        nb_total += 1

    item.nb_articles = nb_total
    item.qualite_extraction = result.qualite_extraction
    item.type_decoupage = result.type_decoupage
    item.texte_integral = result.texte_integral or None
    item.texte_integral_disponible = bool(result.texte_integral)
    item.resume_auto = result.resume_auto or None
    item.source_extraction_attachment_id = attachment.id
    item.updated_at = datetime.utcnow()
    session.add(item)
    session.commit()


@router.get("/attachments/{attachment_id}/download")
def download_watch_attachment(
    attachment_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    from fastapi.responses import Response

    attachment = session.get(RegulatoryWatchAttachment, attachment_id)
    if not attachment or attachment.kind != "fichier":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pièce jointe introuvable")
    return Response(
        content=attachment.contenu,
        media_type=attachment.content_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{attachment.nom_fichier}"'},
    )


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_watch_attachment(
    attachment_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    attachment = session.get(RegulatoryWatchAttachment, attachment_id)
    if not attachment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pièce jointe introuvable")
    session.delete(attachment)
    session.commit()
    return None
