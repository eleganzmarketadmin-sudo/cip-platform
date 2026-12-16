"""
Pack réglementaire RDC — BCC / CENAREF (rubrique 65, demande du 14/12/2026 :
« développer le Pack réglementaire RDC — revue BCC/CENAREF »).

Ce routeur expose en lecture le registre des textes compilés depuis des
sources publiques (voir app/seed.py pour la liste et les liens). Il est
accessible à tout utilisateur authentifié : un pack réglementaire n'est pas
une donnée confidentielle propre à une institution, contrairement au registre
des obligations ou aux dossiers CENAREF.

Rappel impératif (rubrique 53) : ces données sont une AIDE À LA VEILLE, pas
une base juridique certifiée. Le champ `verifie_juridiquement` indique si une
revue humaine sur source primaire (Journal Officiel, bcc.cd, CENAREF) a
confirmé la référence — il reste `false` pour toutes les entrées de ce socle
de démarrage.
"""
import os
import tempfile
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlmodel import Session, select

from .. import ingestion
from ..reconciliation import canonical_key
from ..database import get_session
from ..deps import get_current_user, require_role
from ..models import AuditLog, Obligation, RegulatoryArticle, RegulatoryText, RegulatoryTextAttachment, User
from ..schemas import (
    IngestionSummary,
    RegulatoryTextAttachmentOut,
    RegulatoryTextCreate,
    RegulatoryTextDependencies,
    RegulatoryTextOut,
    RegulatoryTextUpdate,
)

router = APIRouter(prefix="/regulatory-pack", tags=["Conformité réglementaire — Pack réglementaire RDC"])

EDIT_ROLES = ("admin_fonctionnel", "responsable_reglementaire", "admin_technique")


def _log(session: Session, user: User, action: str, detail: str) -> None:
    session.add(AuditLog(institution_id=user.institution_id, user_id=user.id, action=action, detail=detail))


def _texts_with_pdf_flag(session: Session, texts: List[RegulatoryText]) -> List[dict]:
    """Ajoute `pdf_disponible` (voir RegulatoryTextAttachment, demande du
    15/12/2026) à une liste de textes, sans alourdir d'une requête par texte :
    une seule requête pour savoir quels id ont un PDF joint."""
    ids = [t.id for t in texts if t.id is not None]
    attached_ids = set()
    if ids:
        attached_ids = set(session.exec(
            select(RegulatoryTextAttachment.regulatory_text_id).where(
                RegulatoryTextAttachment.regulatory_text_id.in_(ids)
            )
        ).all())
    out = []
    for t in texts:
        d = t.model_dump()
        d["pdf_disponible"] = t.id in attached_ids
        out.append(d)
    return out


def _text_with_pdf_flag(session: Session, text: RegulatoryText) -> dict:
    return _texts_with_pdf_flag(session, [text])[0]


@router.get("", response_model=List[RegulatoryTextOut])
def list_regulatory_texts(
    thematique: Optional[str] = None,
    statut: Optional[str] = None,
    niveau_confiance: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(RegulatoryText)
    if thematique:
        query = query.where(RegulatoryText.thematique == thematique)
    if statut:
        query = query.where(RegulatoryText.statut == statut)
    if niveau_confiance:
        query = query.where(RegulatoryText.niveau_confiance == niveau_confiance)
    return _texts_with_pdf_flag(session, session.exec(query.order_by(RegulatoryText.date_publication)).all())


@router.get("/textes-manquants", response_model=List[RegulatoryTextOut])
def list_missing_texts(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Textes dont la référence ou le contenu n'a pas pu être confirmé par au
    moins une source fiable lors de la compilation (niveau_confiance
    "non_confirme"), à transmettre manuellement par l'institution si elle
    dispose du texte officiel. Déclarée AVANT /{text_id} : un chemin statique
    doit précéder un chemin paramétré en FastAPI pour ne pas être intercepté."""

    query = select(RegulatoryText).where(RegulatoryText.niveau_confiance == "non_confirme")
    return _texts_with_pdf_flag(session, session.exec(query.order_by(RegulatoryText.reference)).all())


@router.get("/{text_id}", response_model=RegulatoryTextOut)
def get_regulatory_text(
    text_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    text = session.get(RegulatoryText, text_id)
    if not text:
        raise HTTPException(status_code=404, detail="Texte réglementaire introuvable")
    return _text_with_pdf_flag(session, text)


@router.get("/{text_id}/dependances", response_model=RegulatoryTextDependencies)
def get_regulatory_text_dependencies(
    text_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Carte de dépendance texte → obligations internes : montre, pour un texte
    réglementaire donné, les obligations du registre de l'institution courante
    qui en découlent (traçabilité source → obligation, rubrique 17). Les
    obligations restent cloisonnées par institution_id, contrairement au texte
    réglementaire lui-même qui est une donnée de référence partagée."""
    from fastapi import HTTPException

    text = session.get(RegulatoryText, text_id)
    if not text:
        raise HTTPException(status_code=404, detail="Texte réglementaire introuvable")

    obligations = session.exec(
        select(Obligation).where(
            Obligation.regulatory_text_id == text_id,
            Obligation.institution_id == current_user.institution_id,
        )
    ).all()
    # Un dict brut plutôt qu'une instance de RegulatoryTextDependencies : FastAPI
    # applique lui-même la conversion depuis les objets ORM (from_attributes) au
    # moment de valider la réponse contre response_model, alors qu'une
    # construction manuelle de ce schéma depuis des objets ORM échoue (Pydantic
    # exige un dict ou une instance du schéma, pas un objet SQLModel).
    return {"texte": _text_with_pdf_flag(session, text), "obligations": obligations}


# ---------------------------------------------------------------------------
# Édition manuelle (demande du 14/12/2026 : "donner la possibilité même plus
# tard de modifier et corriger les contenus") — réservée aux rôles porteurs de
# la conformité réglementaire, jamais ouverte à tout utilisateur authentifié
# comme le sont les routes de lecture ci-dessus.
# ---------------------------------------------------------------------------

@router.post("", response_model=RegulatoryTextOut, status_code=201)
def create_regulatory_text(
    payload: RegulatoryTextCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    text = RegulatoryText(
        **payload.model_dump(),
        statut="actif",
        verifie_juridiquement=False,
        niveau_confiance="source_unique",
        texte_integral_disponible=False,
        modifie_manuellement=True,
        cle_canonique=canonical_key(payload.reference, payload.titre),
    )
    session.add(text)
    _log(session, current_user, "regulatory_text.create", f"Création manuelle {text.reference}")
    session.commit()
    session.refresh(text)
    return _text_with_pdf_flag(session, text)


@router.patch("/{text_id}", response_model=RegulatoryTextOut)
def update_regulatory_text(
    text_id: int,
    payload: RegulatoryTextUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    text = session.get(RegulatoryText, text_id)
    if not text:
        raise HTTPException(status_code=404, detail="Texte réglementaire introuvable")
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(text, field, value)
    if "reference" in data or "titre" in data:
        text.cle_canonique = canonical_key(text.reference, text.titre)
    text.modifie_manuellement = True
    text.updated_at = datetime.utcnow()
    session.add(text)
    _log(session, current_user, "regulatory_text.update", f"Correction {text.reference} (id={text.id})")
    session.commit()
    session.refresh(text)
    return _text_with_pdf_flag(session, text)


# ---------------------------------------------------------------------------
# PDF source joint (demande du 15/12/2026) : « pourriez vous charger ou
# joindre le fichier pdf correspondant à chaque texte ». Jusqu'ici seul le NOM
# du fichier était conservé (`RegulatoryText.source_fichier`) ; ces endpoints
# donnent accès aux octets eux-mêmes, qu'ils aient été importés en masse (voir
# regulatory_pdf_attachment_loader.py, au démarrage) ou déposés un par un ici
# (comme pour /upload ci-dessus, « comme ailleurs »).
# ---------------------------------------------------------------------------

@router.get("/{text_id}/attachment", response_model=RegulatoryTextAttachmentOut)
def get_regulatory_text_attachment(
    text_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    attachment = session.exec(
        select(RegulatoryTextAttachment).where(RegulatoryTextAttachment.regulatory_text_id == text_id)
    ).first()
    if not attachment:
        raise HTTPException(status_code=404, detail="Aucun PDF source n'est joint à ce texte")
    return attachment


@router.get("/{text_id}/attachment/download")
def download_regulatory_text_attachment(
    text_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    attachment = session.exec(
        select(RegulatoryTextAttachment).where(RegulatoryTextAttachment.regulatory_text_id == text_id)
    ).first()
    if not attachment:
        raise HTTPException(status_code=404, detail="Aucun PDF source n'est joint à ce texte")
    safe_name = attachment.nom_fichier.replace('"', "'")
    return Response(
        content=attachment.contenu,
        media_type=attachment.content_type,
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )


@router.post("/{text_id}/attachment", response_model=RegulatoryTextAttachmentOut, status_code=201)
async def upload_regulatory_text_attachment(
    text_id: int,
    fichier: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    text = session.get(RegulatoryText, text_id)
    if not text:
        raise HTTPException(status_code=404, detail="Texte réglementaire introuvable")
    if not fichier.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Seuls les fichiers PDF sont pris en charge")

    content = await fichier.read()
    attachment = session.exec(
        select(RegulatoryTextAttachment).where(RegulatoryTextAttachment.regulatory_text_id == text_id)
    ).first()
    if attachment:
        attachment.nom_fichier = fichier.filename
        attachment.content_type = fichier.content_type or "application/pdf"
        attachment.taille_octets = len(content)
        attachment.contenu = content
        attachment.importe_le = datetime.utcnow()
    else:
        attachment = RegulatoryTextAttachment(
            regulatory_text_id=text_id,
            nom_fichier=fichier.filename,
            content_type=fichier.content_type or "application/pdf",
            taille_octets=len(content),
            contenu=content,
        )
    session.add(attachment)
    _log(
        session, current_user, "regulatory_text.attachment.upload",
        f"PDF joint : {fichier.filename} ({len(content)} octets, texte id={text_id})",
    )
    session.commit()
    session.refresh(attachment)
    return attachment


@router.delete("/{text_id}/attachment", status_code=204)
def delete_regulatory_text_attachment(
    text_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    attachment = session.exec(
        select(RegulatoryTextAttachment).where(RegulatoryTextAttachment.regulatory_text_id == text_id)
    ).first()
    if not attachment:
        raise HTTPException(status_code=404, detail="Aucun PDF source n'est joint à ce texte")
    session.delete(attachment)
    _log(session, current_user, "regulatory_text.attachment.delete", f"Suppression du PDF joint (texte id={text_id})")
    session.commit()
    return None


# ---------------------------------------------------------------------------
# Ingestion automatique d'un nouveau texte (demande du 14/12/2026, point 2) :
# "c'est ce que la plateforme devra faire après téléversement de chaque
# nouveau texte, instruction etc." — reprend exactement la méthode appliquée
# manuellement (voir app/ingestion.py) : extraction → classification
# thématique → découpage par article. AUCUNE donnée n'est inventée : un échec
# d'extraction, une thématique non reconnue ou une absence de structure en
# articles est renvoyé tel quel (voir IngestionSummary), jamais masqué.
# ---------------------------------------------------------------------------

@router.post("/upload", response_model=IngestionSummary, status_code=201)
async def upload_regulatory_text(
    fichier: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    if not fichier.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Seuls les fichiers PDF sont pris en charge par le pipeline d'ingestion")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(await fichier.read())
        tmp_path = tmp.name
    try:
        result = ingestion.run_ingestion_pipeline(tmp_path, fichier.filename)
    finally:
        os.unlink(tmp_path)

    text = RegulatoryText(
        pack="CIP-REGPACK-CD-BCC-PRIMAIRE-1.0",
        reference=result.reference,
        titre=result.titre or fichier.filename,
        type_texte="Instruction",
        autorite="BCC",
        date_publication=result.date_publication,
        statut="actif" if result.qualite_extraction != "echec_extraction" else "à vérifier",
        resume=(
            f"Texte téléversé le {datetime.utcnow().date().isoformat()} — extraction automatique, "
            "non vérifiée juridiquement."
        ),
        thematique=result.thematique,
        verifie_juridiquement=False,
        niveau_confiance="source_unique",
        texte_integral_disponible=bool(result.texte_integral),
        source_fichier=fichier.filename,
        qualite_extraction=result.qualite_extraction,
        nb_articles=len(result.articles),
        cle_canonique=canonical_key(result.reference, result.titre),
    )
    session.add(text)
    session.flush()  # pour obtenir text.id avant de créer les articles liés

    if result.articles:
        for i, art in enumerate(result.articles):
            session.add(RegulatoryArticle(
                regulatory_text_id=text.id,
                kind="article",
                numero=art["numero"],
                titre_section=art.get("titre_section"),
                contenu=art["contenu"],
                sanction_detectee=art.get("sanction_detectee", False),
                ordre=i,
            ))
    elif result.texte_integral:
        session.add(RegulatoryArticle(
            regulatory_text_id=text.id,
            kind="texte_integral",
            numero="Texte intégral",
            contenu=result.texte_integral[:30000],
            ordre=0,
        ))

    _log(
        session, current_user, "regulatory_text.upload",
        f"Téléversement {fichier.filename} → {text.reference} "
        f"({len(result.articles)} article(s), qualité={result.qualite_extraction})",
    )
    session.commit()
    session.refresh(text)

    return IngestionSummary(
        regulatory_text_id=text.id,
        reference=text.reference,
        titre=text.titre,
        thematique=text.thematique,
        qualite_extraction=text.qualite_extraction,
        nb_articles_detectes=len(result.articles),
        texte_integral=bool(result.texte_integral) and not result.articles,
    )
