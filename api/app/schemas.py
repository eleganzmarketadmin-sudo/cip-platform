from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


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
    article_ids: Optional[List[int]] = None
    """Articles du pack réglementaire à référer comme source (demande du
    15/12/2026) — en plus (pas à la place) du champ libre `article`. Si
    `article` est vide et que des articles sont fournis, un résumé lisible
    ("Art. 1, 16") est construit automatiquement côté serveur. Si
    `regulatory_text_id` est vide, il est déduit du premier article fourni."""


class ObligationUpdate(BaseModel):
    statut: Optional[str] = None
    preuve: Optional[str] = None
    responsable: Optional[str] = None
    echeance: Optional[str] = None
    criticite: Optional[str] = None


class ObligationSourceArticleOut(BaseModel):
    """Aperçu d'un article source référencé par une obligation — assez pour
    afficher la traçabilité (registre ↔ pack réglementaire) sans aller
    rechercher l'article un par un côté client."""

    id: int
    numero: str
    titre_section: Optional[str]
    regulatory_text_id: int
    texte_reference: str
    texte_titre: str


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
    articles: List[ObligationSourceArticleOut] = []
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
    source_fichier: Optional[str] = None
    version_document: Optional[str] = None
    qualite_extraction: str = "ok"
    nb_articles: int = 0
    doublon_note: Optional[str] = None
    modifie_manuellement: bool = False
    created_at: datetime
    updated_at: Optional[datetime] = None
    pdf_disponible: bool = Field(
        default=False,
        description="True si le PDF source original est joint (voir /regulatory-pack/{id}/attachment)",
    )
    cle_canonique: Optional[str] = None


class RegulatoryTextAttachmentOut(BaseModel):
    """Métadonnées du PDF source joint à un texte (jamais les octets eux-mêmes)."""

    regulatory_text_id: int
    nom_fichier: str
    content_type: str
    taille_octets: int
    importe_le: datetime


class RegulatoryTextDependencies(BaseModel):
    """Dépendances d'un texte réglementaire : obligations internes qui en découlent
    (rubrique 17), restreintes à l'institution de l'utilisateur authentifié."""

    texte: RegulatoryTextOut
    obligations: list  # list[ObligationOut], déclaré en list souple pour éviter un cycle d'import


class RegulatoryTextCreate(BaseModel):
    """Création manuelle d'un texte réglementaire (hors pipeline d'ingestion
    automatique — ex. saisie d'un texte transmis en dehors d'un PDF)."""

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


class RegulatoryTextUpdate(BaseModel):
    """Correction manuelle d'un texte par un utilisateur habilité — tous les champs
    sont optionnels (mise à jour partielle). Marque automatiquement
    `modifie_manuellement=True` (voir routers/regulatory_pack.py)."""

    reference: Optional[str] = None
    titre: Optional[str] = None
    type_texte: Optional[str] = None
    autorite: Optional[str] = None
    date_publication: Optional[str] = None
    statut: Optional[str] = None
    resume: Optional[str] = None
    lien_source: Optional[str] = None
    thematique: Optional[str] = None
    verifie_juridiquement: Optional[bool] = None
    niveau_confiance: Optional[str] = None
    texte_integral_disponible: Optional[bool] = None
    doublon_note: Optional[str] = None


class RegulatoryArticleOut(BaseModel):
    id: int
    regulatory_text_id: int
    kind: str
    numero: str
    titre_section: Optional[str]
    contenu: str
    sanction_detectee: bool
    montant_sanction: Optional[str]
    entite_responsable: Optional[str]
    direction_responsable: Optional[str]
    statut_conformite: str
    ordre: int
    modifie_manuellement: bool
    created_at: datetime
    updated_at: datetime


class RegulatoryArticleCreate(BaseModel):
    regulatory_text_id: int
    kind: str = "article"
    numero: str
    titre_section: Optional[str] = None
    contenu: str
    sanction_detectee: bool = False
    montant_sanction: Optional[str] = None
    ordre: int = 0


class RegulatoryArticleUpdate(BaseModel):
    """Édition d'un article par un utilisateur habilité — c'est le canal prévu
    pour "modifier et corriger les contenus" (demande explicite du 14/12/2026)."""

    titre_section: Optional[str] = None
    contenu: Optional[str] = None
    sanction_detectee: Optional[bool] = None
    montant_sanction: Optional[str] = None
    entite_responsable: Optional[str] = None
    direction_responsable: Optional[str] = None
    statut_conformite: Optional[str] = None
    ordre: Optional[int] = None


class IngestionSummary(BaseModel):
    """Résumé renvoyé après le téléversement d'un nouveau texte — montre
    immédiatement ce que le pipeline a détecté, pour revue humaine (jamais
    silencieusement considéré comme définitif tant que `verifie_juridiquement`
    reste False)."""

    regulatory_text_id: int
    reference: str
    titre: str
    thematique: str
    qualite_extraction: str
    nb_articles_detectes: int
    texte_integral: bool
    avertissement: str = (
        "Extraction automatique non vérifiée juridiquement. Vérifiez et corrigez "
        "le thème, les articles et le statut de conformité avant toute décision."
    )


class DocReferenceItemOut(BaseModel):
    id: int
    pays: str
    perimetre: str
    code: str
    domaine_cellule: str
    nature: str
    portee: str
    reference_identifiant: Optional[str]
    referentiel_document: str
    autorite_proprietaire: Optional[str]
    priorite: str
    utilisation_cip: Optional[str]
    lien_source: Optional[str]
    verification_reserve: Optional[str]
    statut_collecte: str
    responsable_designe: Optional[str]
    date_validation: Optional[str]
    emplacement_observations: Optional[str]
    regulatory_text_id: Optional[int] = None
    modifie_manuellement: bool
    nb_articles: int = 0
    qualite_extraction: str = "non_extrait"
    texte_integral: Optional[str] = None
    texte_integral_disponible: bool = False
    source_extraction_attachment_id: Optional[int] = None
    cle_canonique: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ReconciliationCandidateOut(BaseModel):
    """Un texte du Pack réglementaire RDC proposé comme correspondance pour
    une entrée de la bibliothèque — jamais rapproché automatiquement, voir
    app/reconciliation.py."""

    regulatory_text_id: int
    reference: str
    titre: str
    methode: str  # "cle_canonique" | "titre_proche"
    confiance: float


class ReconciliationSuggestionOut(BaseModel):
    doc_reference_item_id: int
    code: str
    perimetre: str
    reference_identifiant: Optional[str]
    referentiel_document: str
    statut_collecte: str
    candidats: List[ReconciliationCandidateOut]


class ReconciliationScanOut(BaseModel):
    total_sans_lien: int
    fiables: List[ReconciliationSuggestionOut]
    a_verifier: List[ReconciliationSuggestionOut]
    sans_candidat: int


class ReconciliationConfirmItem(BaseModel):
    doc_reference_item_id: int
    regulatory_text_id: int


class ReconciliationConfirmIn(BaseModel):
    liens: List[ReconciliationConfirmItem]


class ReconciliationConfirmOut(BaseModel):
    confirmes: int
    echecs: List[str]
    items: List[DocReferenceItemOut]


class DocReferenceArticleOut(BaseModel):
    id: int
    doc_reference_item_id: int
    kind: str
    numero: str
    titre_section: Optional[str]
    contenu: str
    sanction_detectee: bool
    montant_sanction: Optional[str]
    ordre: int
    modifie_manuellement: bool
    created_at: datetime
    updated_at: datetime


class DocReferenceArticleUpdate(BaseModel):
    """Édition d'un article extrait automatiquement — même logique que
    RegulatoryArticleUpdate pour le pack réglementaire : canal prévu pour
    corriger un contenu extrait, jamais pour en inventer un."""

    titre_section: Optional[str] = None
    contenu: Optional[str] = None
    sanction_detectee: Optional[bool] = None
    montant_sanction: Optional[str] = None
    ordre: Optional[int] = None


class DocReferenceItemCreate(BaseModel):
    """Ajout manuel d'une entrée à la bibliothèque réglementaire — fusion du
    15/12/2026 de l'ancien onglet « Bibliothèque réglementaire » (statique)
    avec le référentiel par pays : toute nouvelle entrée passe désormais par
    ici, avec pays/périmètre obligatoires pour rester classée comme le reste
    du référentiel (national/international/interne, par département)."""

    pays: str = "RDC"
    perimetre: str
    code: str
    domaine_cellule: str
    nature: str
    portee: str = "interne"
    reference_identifiant: Optional[str] = None
    referentiel_document: str
    autorite_proprietaire: Optional[str] = None
    priorite: str = "P2"
    utilisation_cip: Optional[str] = None
    lien_source: Optional[str] = None
    verification_reserve: Optional[str] = None
    statut_collecte: str = "À rechercher"
    responsable_designe: Optional[str] = None
    date_validation: Optional[str] = None
    emplacement_observations: Optional[str] = None


class DocReferenceAttachmentOut(BaseModel):
    """Métadonnées d'une pièce jointe — jamais le binaire (`contenu`), qui
    n'est servi que par l'endpoint de téléchargement dédié."""

    id: int
    doc_reference_item_id: int
    kind: str
    nom_fichier: Optional[str]
    content_type: Optional[str]
    taille_octets: Optional[int]
    url: Optional[str]
    libelle: Optional[str]
    ajoute_par: Optional[str]
    created_at: datetime


class DocReferenceItemUpdate(BaseModel):
    """Édition du suivi de collecte par l'institution — les champs du fichier
    source (texte, autorité, priorité...) ne sont volontairement pas
    modifiables ici : seule la progression de collecte l'est."""

    statut_collecte: Optional[str] = None
    responsable_designe: Optional[str] = None
    date_validation: Optional[str] = None
    emplacement_observations: Optional[str] = None
    portee: Optional[str] = None  # correction possible si l'import initial a mal classé national/international
    # Rapprochement explicite avec le Pack réglementaire RDC une fois le texte
    # effectivement collecté — voir models.py:DocReferenceItem.regulatory_text_id.
    # None (absent du payload) = inchangé ; null explicite = dé-lier.
    regulatory_text_id: Optional[int] = None


class DocReferenceSyntheseLigne(BaseModel):
    perimetre: str
    total: int
    p1: int
    p2: int
    p3: int
    valides: int
    non_applicables: int
    restant: int
    pct_valide: float


class DocReferenceSynthese(BaseModel):
    pays: str
    lignes: List[DocReferenceSyntheseLigne]
    total: DocReferenceSyntheseLigne


# ---------------------------------------------------------------------------
# Rapports réglementaires (demande du 15/12/2026 — calendrier de soumission +
# relances automatiques)
# ---------------------------------------------------------------------------

class RegulatoryReportOut(BaseModel):
    id: int
    code: str
    nom_rapport: str
    organisme_regulateur: str
    texte_reference: Optional[str]
    regulatory_text_id: Optional[int]
    consequence_non_conformite: Optional[str]
    canal: Optional[str]
    departement: str
    entite: str
    frequence: str
    regle_echeance: Optional[str]
    email_responsable: Optional[str]
    responsable_nom: Optional[str]
    prochaine_echeance: Optional[str]
    jours_relance: str
    date_derniere_soumission: Optional[datetime]
    statut: str  # calculé : à_planifier | à_venir | à_relancer | en_retard
    modifie_manuellement: bool
    created_at: datetime
    updated_at: datetime


class RegulatoryReportUpdate(BaseModel):
    """Édition du suivi d'exploitation — les champs d'origine du fichier
    source (organisme, texte, canal...) restent modifiables ici aussi, au cas
    où une correction serait nécessaire, mais ne sont normalement pas
    retouchés en usage courant."""

    nom_rapport: Optional[str] = None
    organisme_regulateur: Optional[str] = None
    texte_reference: Optional[str] = None
    regulatory_text_id: Optional[int] = None
    consequence_non_conformite: Optional[str] = None
    canal: Optional[str] = None
    departement: Optional[str] = None
    entite: Optional[str] = None
    frequence: Optional[str] = None
    regle_echeance: Optional[str] = None
    email_responsable: Optional[str] = None
    responsable_nom: Optional[str] = None
    prochaine_echeance: Optional[str] = None
    jours_relance: Optional[str] = None


class RegulatoryReportCreate(BaseModel):
    nom_rapport: str
    organisme_regulateur: str
    texte_reference: Optional[str] = None
    regulatory_text_id: Optional[int] = None
    consequence_non_conformite: Optional[str] = None
    canal: Optional[str] = None
    departement: str
    entite: str = "Head Office"
    frequence: str
    regle_echeance: Optional[str] = None
    email_responsable: Optional[str] = None
    responsable_nom: Optional[str] = None
    prochaine_echeance: Optional[str] = None
    jours_relance: str = "7,1"


class RegulatoryReportSubmitRequest(BaseModel):
    commentaire: Optional[str] = None
    prochaine_echeance_suivante: Optional[str] = None  # si fourni, remplace la date proposée automatiquement


class RegulatoryReportHistoryOut(BaseModel):
    id: int
    regulatory_report_id: int
    echeance: Optional[str]
    date_soumission: datetime
    commentaire: Optional[str]
    soumis_par: Optional[str]


# ---------------------------------------------------------------------------
# Veille réglementaire / Relations BCC / Mises à l'index & gels (demande du
# 16/12/2026 : « développer dans le détail » ces sous-menus — jusque-là de
# simples tableaux de démonstration codés en dur dans le prototype).
# ---------------------------------------------------------------------------

class RegulatoryWatchItemOut(BaseModel):
    id: int
    date: str
    source: str
    titre: str
    impact: str
    lien: Optional[str]
    verifie: bool
    statut_suivi: str
    responsable_suivi: Optional[str]
    commentaire: Optional[str]
    modifie_manuellement: bool
    departements_concernes: Optional[str] = None
    nb_articles: int = 0
    qualite_extraction: str = "non_extrait"
    type_decoupage: str = "aucun"
    texte_integral: Optional[str] = None
    texte_integral_disponible: bool = False
    resume_auto: Optional[str] = None
    source_extraction_attachment_id: Optional[int] = None
    cle_canonique: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class RegulatoryWatchItemCreate(BaseModel):
    date: str
    source: str
    titre: str
    impact: str
    lien: Optional[str] = None
    verifie: bool = False
    statut_suivi: str = "À analyser"
    responsable_suivi: Optional[str] = None
    commentaire: Optional[str] = None
    departements_concernes: Optional[str] = None


class RegulatoryWatchItemUpdate(BaseModel):
    """Édition — y compris la correction des champs d'origine (date, source,
    titre, impact, lien), contrairement à la bibliothèque réglementaire : une
    veille réglementaire n'a pas de "fichier source" figé à préserver, elle
    est amendée au fil de l'eau par la cellule de veille elle-même."""

    date: Optional[str] = None
    source: Optional[str] = None
    titre: Optional[str] = None
    impact: Optional[str] = None
    lien: Optional[str] = None
    verifie: Optional[bool] = None
    statut_suivi: Optional[str] = None
    responsable_suivi: Optional[str] = None
    commentaire: Optional[str] = None
    departements_concernes: Optional[str] = None


class RegulatoryWatchAttachmentOut(BaseModel):
    id: int
    regulatory_watch_item_id: int
    kind: str
    nom_fichier: Optional[str]
    content_type: Optional[str]
    taille_octets: Optional[int]
    url: Optional[str]
    libelle: Optional[str]
    ajoute_par: Optional[str]
    created_at: datetime


class RegulatoryWatchArticleOut(BaseModel):
    id: int
    regulatory_watch_item_id: int
    kind: str
    numero: str
    titre_section: Optional[str]
    contenu: str
    sanction_detectee: bool
    montant_sanction: Optional[str]
    ordre: int
    modifie_manuellement: bool
    created_at: datetime
    updated_at: datetime


class RegulatoryWatchArticleUpdate(BaseModel):
    titre_section: Optional[str] = None
    contenu: Optional[str] = None
    sanction_detectee: Optional[bool] = None
    montant_sanction: Optional[str] = None
    ordre: Optional[int] = None


class BccCorrespondanceOut(BaseModel):
    id: int
    reference: str
    objet: str
    type_correspondance: str
    date_reception: Optional[str]
    echeance_reponse: Optional[str]
    statut: str
    responsable: Optional[str]
    observations: Optional[str]
    modifie_manuellement: bool
    created_at: datetime
    updated_at: datetime


class BccCorrespondanceCreate(BaseModel):
    reference: str
    objet: str
    type_correspondance: str = "Requête"
    date_reception: Optional[str] = None
    echeance_reponse: Optional[str] = None
    statut: str = "En cours"
    responsable: Optional[str] = None
    observations: Optional[str] = None


class BccCorrespondanceUpdate(BaseModel):
    objet: Optional[str] = None
    type_correspondance: Optional[str] = None
    date_reception: Optional[str] = None
    echeance_reponse: Optional[str] = None
    statut: Optional[str] = None
    responsable: Optional[str] = None
    observations: Optional[str] = None


class SanctionMeasureOut(BaseModel):
    id: int
    decision: str
    nature: str
    client_concerne: str
    autorite_emettrice: Optional[str]
    date_decision: Optional[str]
    statut_execution: str
    preuve_archivee: bool
    observations: Optional[str]
    modifie_manuellement: bool
    created_at: datetime
    updated_at: datetime


class SanctionMeasureCreate(BaseModel):
    decision: str
    nature: str = "Gel judiciaire"
    client_concerne: str
    autorite_emettrice: Optional[str] = None
    date_decision: Optional[str] = None
    statut_execution: str = "À exécuter"
    preuve_archivee: bool = False
    observations: Optional[str] = None


class SanctionMeasureUpdate(BaseModel):
    nature: Optional[str] = None
    client_concerne: Optional[str] = None
    autorite_emettrice: Optional[str] = None
    date_decision: Optional[str] = None
    statut_execution: Optional[str] = None
    preuve_archivee: Optional[bool] = None
    observations: Optional[str] = None
