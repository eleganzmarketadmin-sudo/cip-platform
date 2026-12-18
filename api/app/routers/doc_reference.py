"""Référentiel documentaire de conformité, par pays (rubrique 65 — demande du
15/12/2026 : « mettre en place un menu référentiel documentaire par pays »,
en utilisant pour la RDC le fichier fourni par l'institution elle-même,
CIP_Referentiel_documentaire_Conformite_RDC.xlsx du 14/12/2026).

Accessible en lecture à tout utilisateur authentifié (comme le pack
réglementaire — ce n'est pas une donnée confidentielle propre à une
institution). Seul le SUIVI DE COLLECTE (statut, responsable, date de
validation, observations) est modifiable, et réservé aux rôles métier
concernés : chaque "Responsable" de département peut corriger son propre
périmètre, au même titre que les admins.
"""
import os
import tempfile
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlmodel import Session, select

from .. import ingestion
from ..database import get_session
from ..reconciliation import canonical_key, find_candidates, inherit_collected_content
from ..deps import EXPORT_ROLES, get_current_user, require_role
from ..export_utils import build_pdf_table, build_xlsx_table
from ..models import DocReferenceArticle, DocReferenceAttachment, DocReferenceItem, RegulatoryText, User
from ..schemas import (
    DocReferenceAttachmentOut,
    DocReferenceItemCreate,
    DocReferenceItemOut,
    DocReferenceItemUpdate,
    DocReferenceSynthese,
    DocReferenceSyntheseLigne,
    ReconciliationCandidateOut,
    ReconciliationConfirmIn,
    ReconciliationConfirmOut,
    ReconciliationScanOut,
    ReconciliationSuggestionOut,
)

router = APIRouter(prefix="/doc-reference", tags=["Documentation réglementaire — Bibliothèque réglementaire (référentiel par pays)"])

EDIT_ROLES = (
    "admin_fonctionnel",
    "admin_technique",
    "responsable_reglementaire",
    "responsable_lbcftp",
    "responsable_kyc",
)

VALID_STATUTS = (
    "À rechercher",
    "À collecter",
    "À élaborer",
    "Reçu",
    "En validation",
    "Validé",
    "Non applicable",
)

VALID_PORTEES = ("national", "international", "interne")

# Pièces jointes : stockées en base (pas d'espace de stockage objet provisionné
# pour ce prototype — voir DocReferenceAttachment) — on limite donc la taille
# et les types acceptés pour rester raisonnable en volume.
ATTACHMENT_MAX_BYTES = 15 * 1024 * 1024  # 15 Mo
ATTACHMENT_ALLOWED_EXTENSIONS = (".pdf", ".doc", ".docx", ".png", ".jpg", ".jpeg")


@router.get("/pays", response_model=List[str])
def list_pays(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Pays disponibles dans le référentiel — alimente le menu pays du front."""
    rows = session.exec(select(DocReferenceItem.pays).distinct()).all()
    return sorted(rows)


@router.get("", response_model=List[DocReferenceItemOut])
def list_items(
    pays: str = "RDC",
    perimetre: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(DocReferenceItem).where(DocReferenceItem.pays == pays)
    if perimetre:
        query = query.where(DocReferenceItem.perimetre == perimetre)
    query = query.order_by(DocReferenceItem.perimetre, DocReferenceItem.code)
    return session.exec(query).all()


@router.post("", response_model=DocReferenceItemOut, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: DocReferenceItemCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    """Ajout manuel à la bibliothèque réglementaire (fusion du 15/12/2026 des
    anciens onglets « Bibliothèque réglementaire » et « Référentiel
    documentaire par pays » en un seul, avec la notion de pays/périmètre
    conservée pour toute nouvelle entrée)."""
    if payload.statut_collecte not in VALID_STATUTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Statut de collecte invalide — valeurs possibles : {', '.join(VALID_STATUTS)}",
        )
    if payload.portee not in VALID_PORTEES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Portée invalide — valeurs possibles : {', '.join(VALID_PORTEES)}",
        )
    pays = (payload.pays or "RDC").strip() or "RDC"
    perimetre = payload.perimetre.strip()
    code = payload.code.strip()
    if not perimetre or not code or not payload.referentiel_document.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Périmètre, code et nom du référentiel/document sont obligatoires",
        )
    existing = session.exec(
        select(DocReferenceItem).where(
            DocReferenceItem.pays == pays,
            DocReferenceItem.perimetre == perimetre,
            DocReferenceItem.code == code,
        )
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Une entrée avec le code « {code} » existe déjà pour {pays} / {perimetre}",
        )
    data = payload.model_dump()
    data.update(pays=pays, perimetre=perimetre, code=code)
    item = DocReferenceItem(
        **data,
        modifie_manuellement=True,
        cle_canonique=canonical_key(payload.reference_identifiant, payload.referentiel_document),
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.get("/synthese", response_model=DocReferenceSynthese)
def synthese(
    pays: str = "RDC",
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Équivalent live de la feuille "Synthèse" du fichier source : calculé à
    partir de l'état réel de la base, jamais des chiffres figés du fichier
    d'origine (qui ne reflètent que l'instantané du 14/12/2026)."""
    items = session.exec(select(DocReferenceItem).where(DocReferenceItem.pays == pays)).all()
    if not items:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Aucun référentiel pour le pays « {pays} »")

    def ligne_pour(perimetre: Optional[str], subset: list) -> DocReferenceSyntheseLigne:
        total = len(subset)
        p1 = sum(1 for i in subset if i.priorite == "P1")
        p2 = sum(1 for i in subset if i.priorite == "P2")
        p3 = sum(1 for i in subset if i.priorite == "P3")
        valides = sum(1 for i in subset if i.statut_collecte == "Validé")
        non_applicables = sum(1 for i in subset if i.statut_collecte == "Non applicable")
        restant = total - valides - non_applicables
        pct = round(100 * valides / total, 1) if total else 0.0
        return DocReferenceSyntheseLigne(
            perimetre=perimetre or "TOTAL", total=total, p1=p1, p2=p2, p3=p3,
            valides=valides, non_applicables=non_applicables, restant=restant, pct_valide=pct,
        )

    perimetres = sorted(set(i.perimetre for i in items))
    lignes = [ligne_pour(p, [i for i in items if i.perimetre == p]) for p in perimetres]
    total = ligne_pour(None, items)
    return DocReferenceSynthese(pays=pays, lignes=lignes, total=total)


@router.get("/reconciliation-suggestions", response_model=ReconciliationScanOut)
def reconciliation_suggestions(
    pays: str = "RDC",
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    """Rapprochement entre la bibliothèque réglementaire et le Pack
    réglementaire RDC (demande du 16/12/2026 : « il n'est pas possible que
    dans la même plateforme une instruction soit dispo dans un menu et pas
    dans un autre [...] croiser ramener les infos et détail existant »).

    Remplace une recherche manuelle dans ~100+ textes par une liste courte de
    SUGGESTIONS à valider. Ne modifie RIEN en base — voir
    /reconciliation-confirm pour appliquer un choix, et
    app/reconciliation.py pour le rappel de la règle « jamais déduit
    automatiquement » (honnêteté réglementaire, rubrique 53).

    Deux niveaux de confiance, pour ne jamais présenter une simple
    ressemblance textuelle comme une certitude :
    - `fiables` (clé canonique identique — même type de texte, même numéro,
      même modification) : une seule vraie correspondance plausible,
      sélectionnable en lot.
    - `a_verifier` (ressemblance d'intitulé seulement) : à examiner un par un,
      jamais présélectionné.
    """
    pack_texts = session.exec(select(RegulatoryText)).all()
    pack_index = [(t.id, t.reference, t.titre, t.cle_canonique) for t in pack_texts]

    items = session.exec(
        select(DocReferenceItem).where(
            DocReferenceItem.pays == pays,
            DocReferenceItem.regulatory_text_id.is_(None),
            DocReferenceItem.statut_collecte != "Non applicable",
        )
    ).all()

    fiables, a_verifier, sans_candidat = [], [], 0
    for item in items:
        candidats = find_candidates(item.reference_identifiant, item.referentiel_document, pack_index)
        if not candidats:
            sans_candidat += 1
            continue
        suggestion = ReconciliationSuggestionOut(
            doc_reference_item_id=item.id,
            code=item.code,
            perimetre=item.perimetre,
            reference_identifiant=item.reference_identifiant,
            referentiel_document=item.referentiel_document,
            statut_collecte=item.statut_collecte,
            candidats=[
                ReconciliationCandidateOut(
                    regulatory_text_id=c.regulatory_text_id, reference=c.reference,
                    titre=c.titre, methode=c.methode, confiance=c.confiance,
                )
                for c in candidats
            ],
        )
        if candidats[0].methode == "cle_canonique":
            fiables.append(suggestion)
        else:
            a_verifier.append(suggestion)

    return ReconciliationScanOut(
        total_sans_lien=len(items), fiables=fiables, a_verifier=a_verifier, sans_candidat=sans_candidat,
    )


@router.post("/reconciliation-confirm", response_model=ReconciliationConfirmOut)
def reconciliation_confirm(
    payload: ReconciliationConfirmIn,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    """Applique les rapprochements choisis par l'utilisateur (jamais
    appliqués automatiquement par /reconciliation-suggestions ci-dessus —
    cette confirmation EST l'action humaine explicite qu'exige le champ
    DocReferenceItem.regulatory_text_id)."""
    confirmes = 0
    echecs: list[str] = []
    items_out = []
    for lien in payload.liens:
        item = session.get(DocReferenceItem, lien.doc_reference_item_id)
        if not item:
            echecs.append(f"Entrée {lien.doc_reference_item_id} introuvable")
            continue
        text = session.get(RegulatoryText, lien.regulatory_text_id)
        if not text:
            echecs.append(f"Texte du pack {lien.regulatory_text_id} introuvable (entrée {item.code})")
            continue
        item.regulatory_text_id = text.id

        # Retour du 18/12/2026 : la confirmation ne doit pas se limiter à
        # poser le lien d'ID — il faut aussi rapatrier ce qui est déjà
        # réellement collecté côté Pack réglementaire (PDF + articles
        # extraits), plutôt que de laisser l'entrée de la bibliothèque
        # attendre un nouveau téléversement du même document.
        rapatrie = inherit_collected_content(session, item, text, current_user.full_name)

        # Le statut de collecte n'avance que si quelque chose de réel a
        # effectivement été rapatrié (PDF et/ou articles) — jamais sur la
        # seule foi du lien, ce qui reviendrait à afficher "Reçu" pour un
        # texte du pack lui-même encore vide (honnêteté réglementaire).
        if rapatrie["contenu_recupere"] and item.statut_collecte in ("À rechercher", "À collecter", "À élaborer"):
            item.statut_collecte = "Reçu"
        item.modifie_manuellement = True
        item.updated_at = datetime.utcnow()
        session.add(item)
        confirmes += 1
        items_out.append(item)
    session.commit()
    for item in items_out:
        session.refresh(item)
    # Retourné comme dict (pas ReconciliationConfirmOut(...) directement) pour
    # laisser FastAPI appliquer sa propre conversion depuis les attributs des
    # instances SQLModel de `items_out` (un constructeur pydantic direct
    # exigerait des dicts déjà compatibles, ce que ne sont pas des objets ORM).
    return {"confirmes": confirmes, "echecs": echecs, "items": items_out}


_DOCREF_EXPORT_HEADERS = [
    "Code", "Périmètre", "Domaine/cellule", "Nature", "Portée", "Référence/identifiant",
    "Référentiel/document", "Autorité/propriétaire", "Priorité", "Statut de collecte", "Responsable désigné",
]


def _docref_export_row(i: DocReferenceItem) -> list:
    return [
        i.code, i.perimetre, i.domaine_cellule, i.nature, i.portee, i.reference_identifiant or "—",
        i.referentiel_document, i.autorite_proprietaire or "—", i.priorite, i.statut_collecte,
        i.responsable_designe or "—",
    ]


@router.get("/export.xlsx")
def export_docref_xlsx(
    pays: str = "RDC",
    perimetre: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EXPORT_ROLES)),
):
    """Demande du 15/12/2026 : « rajouter une option de téléchargement [...]
    étaler aux besoins de notre plateforme » — export de la bibliothèque
    réglementaire (référentiel documentaire par pays)."""
    items = list_items(pays=pays, perimetre=perimetre, session=session, current_user=current_user)
    rows = [_docref_export_row(i) for i in items]
    content = build_xlsx_table(f"Bibliothèque réglementaire — {pays}", _DOCREF_EXPORT_HEADERS, rows)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="bibliotheque-reglementaire-{pays}.xlsx"'},
    )


@router.get("/export.pdf")
def export_docref_pdf(
    pays: str = "RDC",
    perimetre: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EXPORT_ROLES)),
):
    from datetime import datetime as _dt

    items = list_items(pays=pays, perimetre=perimetre, session=session, current_user=current_user)
    rows = [_docref_export_row(i) for i in items]
    content = build_pdf_table(
        f"Bibliothèque réglementaire — {pays}",
        f"{len(rows)} entrée(s)" + (f" — périmètre : {perimetre}" if perimetre else ""),
        _DOCREF_EXPORT_HEADERS, rows,
        generated_note=f"Généré le {_dt.utcnow().strftime('%d/%m/%Y %H:%M')} UTC",
    )
    return Response(
        content=content, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="bibliotheque-reglementaire-{pays}.pdf"'},
    )


@router.get("/{item_id}", response_model=DocReferenceItemOut)
def get_item(
    item_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Lecture d'une seule entrée — utilisé notamment pour rafraîchir l'état
    d'extraction (nb_articles, qualite_extraction...) après l'ajout d'un PDF,
    sans recharger toute la liste du référentiel. Déclarée après toutes les
    routes à chemin fixe (/pays, /synthese, /export.xlsx, /export.pdf) pour
    ne pas les intercepter malgré le typage int du paramètre."""
    item = session.get(DocReferenceItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrée du référentiel introuvable")
    return item


@router.patch("/{item_id}", response_model=DocReferenceItemOut)
def update_item(
    item_id: int,
    payload: DocReferenceItemUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    item = session.get(DocReferenceItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrée du référentiel introuvable")

    data = payload.model_dump(exclude_unset=True)
    if "statut_collecte" in data and data["statut_collecte"] not in VALID_STATUTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Statut de collecte invalide — valeurs possibles : {', '.join(VALID_STATUTS)}",
        )
    lien_texte = None
    if data.get("regulatory_text_id") is not None:
        lien_texte = session.get(RegulatoryText, data["regulatory_text_id"])
        if not lien_texte:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Texte du pack réglementaire introuvable")
    for field, value in data.items():
        setattr(item, field, value)
    if "reference_identifiant" in data or "referentiel_document" in data:
        item.cle_canonique = canonical_key(item.reference_identifiant, item.referentiel_document)
    if lien_texte is not None:
        # Même règle que /reconciliation-confirm (demande du 18/12/2026) : un
        # rapprochement manuel, via le formulaire de rattachement, rapatrie
        # lui aussi le PDF et les articles déjà extraits côté Pack
        # réglementaire — pas seulement l'identifiant du lien.
        rapatrie = inherit_collected_content(session, item, lien_texte, current_user.full_name)
        if rapatrie["contenu_recupere"] and item.statut_collecte in ("À rechercher", "À collecter", "À élaborer"):
            item.statut_collecte = "Reçu"
    item.modifie_manuellement = True
    item.updated_at = datetime.utcnow()
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


# ---------------------------------------------------------------------------
# Pièces jointes (demande du 15/12/2026 : « ajouter une option de joindre le
# fichier ou le document (pdf, word, url, etc.) »)
# ---------------------------------------------------------------------------

@router.get("/{item_id}/attachments", response_model=List[DocReferenceAttachmentOut])
def list_attachments(
    item_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    item = session.get(DocReferenceItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrée du référentiel introuvable")
    rows = session.exec(
        select(DocReferenceAttachment)
        .where(DocReferenceAttachment.doc_reference_item_id == item_id)
        .order_by(DocReferenceAttachment.created_at.desc())
    ).all()
    return rows


@router.post("/{item_id}/attachments", response_model=DocReferenceAttachmentOut, status_code=status.HTTP_201_CREATED)
async def add_attachment(
    item_id: int,
    libelle: Optional[str] = Form(None),
    url: Optional[str] = Form(None),
    fichier: Optional[UploadFile] = File(None),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    """Un seul des deux doit être fourni : soit `fichier` (PDF/Word/image),
    soit `url` (lien externe — site officiel, portail BCC/GAFI...). Rien n'est
    inventé ni déduit : un champ absent reste absent (pas de placeholder)."""
    item = session.get(DocReferenceItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrée du référentiel introuvable")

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
        attachment = DocReferenceAttachment(
            doc_reference_item_id=item_id,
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
        attachment = DocReferenceAttachment(
            doc_reference_item_id=item_id,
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

    # Extraction automatique du contenu (demande du 16/12/2026 : « voir le
    # contenu et/ou articles extraits comme dans Pack réglementaire RDC »),
    # reprenant le même pipeline que le pack réglementaire (app/ingestion.py).
    # Uniquement pour un PDF effectivement joint — jamais pour un lien, un
    # Word ou une image, que ce pipeline ne sait pas traiter.
    if attachment.kind == "fichier" and (attachment.nom_fichier or "").lower().endswith(".pdf"):
        _extract_doc_reference_content(session, item, attachment)

    return attachment


def _extract_doc_reference_content(
    session: Session, item: DocReferenceItem, attachment: DocReferenceAttachment
) -> None:
    """Lance le pipeline d'ingestion (app/ingestion.py) sur le PDF qui vient
    d'être joint, et met à jour le contenu extrait de l'entrée de la
    bibliothèque. Les articles déjà corrigés manuellement (modifie_manuellement)
    sont préservés — jamais écrasés par un nouveau PDF joint (même règle que
    bulk_import_logic.py pour le pack réglementaire)."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(attachment.contenu or b"")
        tmp_path = tmp.name
    try:
        result = ingestion.run_ingestion_pipeline(tmp_path, attachment.nom_fichier or "document.pdf")
    finally:
        os.unlink(tmp_path)

    existing = session.exec(
        select(DocReferenceArticle).where(DocReferenceArticle.doc_reference_item_id == item.id)
    ).all()
    preserved_numeros = {a.numero for a in existing if a.modifie_manuellement}
    for a in existing:
        if not a.modifie_manuellement:
            session.delete(a)

    nb_total = len(preserved_numeros)
    for i, art in enumerate(result.articles):
        if art.get("numero") in preserved_numeros:
            continue
        session.add(DocReferenceArticle(
            doc_reference_item_id=item.id,
            kind=art.get("kind", "article"),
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
    item.texte_integral = result.texte_integral or None
    item.texte_integral_disponible = bool(result.texte_integral)
    item.source_extraction_attachment_id = attachment.id
    item.updated_at = datetime.utcnow()
    session.add(item)
    session.commit()


@router.get("/attachments/{attachment_id}/download")
def download_attachment(
    attachment_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    attachment = session.get(DocReferenceAttachment, attachment_id)
    if not attachment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pièce jointe introuvable")
    if attachment.kind != "fichier" or not attachment.contenu:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cette pièce jointe est un lien, pas un fichier téléchargeable")
    filename = attachment.nom_fichier or f"document-{attachment.id}"
    return Response(
        content=attachment.contenu,
        media_type=attachment.content_type or "application/octet-stream",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attachment(
    attachment_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    attachment = session.get(DocReferenceAttachment, attachment_id)
    if not attachment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pièce jointe introuvable")
    session.delete(attachment)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
