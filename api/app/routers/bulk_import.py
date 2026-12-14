"""
Import en masse du pack réglementaire via API — utile pour pousser un lot
préparé hors-ligne sans passer par un redéploiement (voir aussi le hook de
démarrage dans main.py, qui charge automatiquement le corpus BCC déjà
extrait depuis app/data/bulk_import_bcc/ au premier démarrage avec
CIP_RUN_BULK_IMPORT_BCC=true).

Route réservée aux rôles porteurs de la conformité réglementaire. Upsert par
(pack, reference) — un réimport ne duplique jamais un texte déjà poussé, et
ne réécrase jamais une correction manuelle déjà apportée (voir
app/bulk_import_logic.py).
"""
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session

from ..bulk_import_logic import apply_bulk_import
from ..database import get_session
from ..deps import require_role
from ..models import User

router = APIRouter(prefix="/admin/bulk-import", tags=["Administration — Import en masse"])

EDIT_ROLES = ("admin_fonctionnel", "responsable_reglementaire", "admin_technique")


class BulkArticleIn(BaseModel):
    kind: str = "article"
    numero: str
    titre_section: Optional[str] = None
    contenu: str
    sanction_detectee: bool = False
    montant_sanction: Optional[str] = None


class BulkTextIn(BaseModel):
    pack: str = "CIP-REGPACK-CD-BCC-PRIMAIRE-1.0"
    reference: str
    titre: str
    type_texte: str = "Instruction"
    autorite: str = "BCC"
    date_publication: Optional[str] = None
    resume: str = ""
    thematique: str = "À classer manuellement"
    source_fichier: Optional[str] = None
    version_document: Optional[str] = None
    qualite_extraction: str = "ok"
    doublon_note: Optional[str] = None
    niveau_confiance: str = "source_unique"
    articles: List[BulkArticleIn] = []


class BulkImportRequest(BaseModel):
    textes: List[BulkTextIn]


class BulkImportResult(BaseModel):
    textes_crees: int
    textes_mis_a_jour: int
    textes_ignores_modifies_manuellement: int
    articles_importes: int


@router.post("", response_model=BulkImportResult)
def bulk_import(
    payload: BulkImportRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    counts = apply_bulk_import(
        session,
        [t.model_dump() for t in payload.textes],
        institution_id=current_user.institution_id,
        user_id=current_user.id,
        audit_detail_prefix="bulk_import.api",
    )
    return BulkImportResult(
        textes_crees=counts.textes_crees,
        textes_mis_a_jour=counts.textes_mis_a_jour,
        textes_ignores_modifies_manuellement=counts.textes_ignores_modifies_manuellement,
        articles_importes=counts.articles_importes,
    )
