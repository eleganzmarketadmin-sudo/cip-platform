"""
Modèle de données du socle serveur CIP.

Reprend, en base relationnelle réelle, les entités déjà illustrées dans le
prototype d'interface (données de démonstration) : institutions (multi-banque,
rubrique 65), utilisateurs et rôles (rubrique 46), obligations réglementaires
(rubrique 17) et journal d'audit (rubrique 36 / 45).

Ceci est un socle de démarrage (Phase 1-2 de la rubrique 72), pas un schéma
définitif : il devra être complété (alertes AML, screening, KYC, CENAREF, etc.)
avant toute exploitation bancaire réelle.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import Column, LargeBinary
from sqlmodel import Field, SQLModel


class Institution(SQLModel, table=True):
    """Une banque cliente de l'éditeur CIP (rubrique 65 : isolation multi-institutions)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    country_code: str = Field(default="CD", description="Code pays ISO — CD = RDC")
    regulatory_pack: str = Field(
        default="CIP-REGPACK-CD-1.0",
        description="Référence du pack réglementaire appliqué (rubrique 65)",
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)


class User(SQLModel, table=True):
    """Un utilisateur de la plateforme, toujours rattaché à une institution.

    Le cloisonnement (rubrique 24/29/45 : moindre privilège par défaut) est
    appliqué au niveau des requêtes : voir app/deps.py et chaque routeur, qui
    filtrent systématiquement par institution_id du porteur du jeton.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    institution_id: int = Field(foreign_key="institution.id", index=True)
    email: str = Field(index=True, unique=True)
    hashed_password: str
    full_name: str
    role: str = Field(
        default="analyste",
        description="admin_fonctionnel | responsable_lbcftp | responsable_reglementaire | "
        "responsable_kyc | analyste | auditeur | admin_technique",
    )
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Obligation(SQLModel, table=True):
    """Registre des obligations réglementaires (rubrique 17), version base réelle
    du registre déjà illustré dans le prototype d'interface."""

    id: Optional[int] = Field(default=None, primary_key=True)
    institution_id: int = Field(foreign_key="institution.id", index=True)
    reference: str
    texte: str
    autorite: str
    article: Optional[str] = None
    direction: str
    responsable: Optional[str] = None
    echeance: Optional[str] = None
    criticite: str = Field(default="Moyenne")
    statut: str = Field(default="En analyse")
    preuve: Optional[str] = None
    regulatory_text_id: Optional[int] = Field(
        default=None,
        foreign_key="regulatorytext.id",
        description="Texte du pack réglementaire RDC dont découle cette obligation (traçabilité source → obligation)",
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ObligationArticleLink(SQLModel, table=True):
    """Lien structuré entre une obligation et un ou plusieurs articles sources
    du pack réglementaire (demande du 15/12/2026 : « en créant on doit avoir
    la possibilité de référer 1 ou plusieurs article de ce document comme
    référence »). Complète le champ libre `Obligation.article` (conservé pour
    les obligations saisies sans lien vers le pack réglementaire) sans le
    remplacer : une obligation créée depuis le pack a les deux — le texte
    libre (résumé lisible, ex. "Art. 1, 16") ET ce lien structuré (permettant
    de retrouver/afficher le contenu exact des articles)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    obligation_id: int = Field(foreign_key="obligation.id", index=True)
    regulatory_article_id: int = Field(foreign_key="regulatoryarticle.id", index=True)


class AuditLog(SQLModel, table=True):
    """Journal d'audit infalsifiable des actions sensibles (rubrique 36/45)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    institution_id: int = Field(foreign_key="institution.id", index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id")
    action: str
    detail: str = ""
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class RegulatoryText(SQLModel, table=True):
    """Pack réglementaire RDC — BCC / CENAREF (rubrique 65).

    Données de référence GLOBALES à l'éditeur (pas de institution_id : un pack
    réglementaire est partagé par toutes les institutions d'un même pays), à la
    différence des autres tables qui sont cloisonnées par institution.

    IMPORTANT (honnêteté réglementaire, rubrique 53) : ce tableau est une
    COMPILATION, à partir de sources publiques (sites officiels, GAFI/GABAC,
    presse spécialisée), des textes identifiés comme applicables. Ce n'est PAS
    une base juridique certifiée : chaque référence doit être vérifiée auprès
    du Journal Officiel de la RDC, de la BCC (bcc.cd) ou de la CENAREF avant
    tout usage de conformité réel. Le champ `verifie_juridiquement` reste à
    `False` tant qu'une revue juridique humaine n'a pas été faite.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    pack: str = Field(default="CIP-REGPACK-CD-1.0", index=True)
    reference: str = Field(index=True, description="Ex. Loi n°22/068, Instruction n°15 bis")
    titre: str
    type_texte: str = Field(
        description="loi | décret | instruction_bcc | arrêté | stratégie_nationale | évaluation_internationale"
    )
    autorite: str = Field(description="BCC | CENAREF | Assemblée Nationale | Ministère des Finances | GAFI/GABAC")
    date_publication: Optional[str] = None
    statut: str = Field(
        default="en_vigueur",
        description="en_vigueur | abrogé | à_venir | suivi_international | projet_de_loi",
    )
    resume: str = Field(description="Résumé reformulé — jamais une reproduction verbatim du texte")
    lien_source: Optional[str] = None
    thematique: str = Field(
        description="LBC/FTP | KYC | prudentiel | change | CENAREF | supervision | anti-corruption | cadre_international"
    )
    verifie_juridiquement: bool = Field(
        default=False,
        description="Reste False tant qu'un juriste n'a pas confirmé la référence sur source officielle primaire",
    )
    niveau_confiance: str = Field(
        default="source_unique",
        description=(
            "multi_sources (référence confirmée par au moins deux sources indépendantes) | "
            "source_unique (une seule source trouvée) | non_confirme (référence non retrouvée "
            "lors des recherches, conservée uniquement pour mémoire et à faire confirmer par "
            "l'institution — voir /regulatory-pack/textes-manquants)"
        ),
    )
    texte_integral_disponible: bool = Field(
        default=False,
        description="True si le texte intégral (pas seulement un résumé) a pu être chargé dans la bibliothèque documentaire",
    )

    # --- Ajouts du 14/12/2026 : import du corpus BCC à partir des PDF sources
    # réels (répertoire thématique + fiches par article + tarifs), fournis par
    # l'institution elle-même, par opposition au pack "CIP-REGPACK-CD-1.0"
    # ci-dessus qui est une compilation à partir de sources secondaires
    # publiques. Champs optionnels pour ne rien casser côté pack existant.
    source_fichier: Optional[str] = Field(
        default=None, description="Nom du fichier PDF source tel que reçu de l'institution"
    )
    version_document: Optional[str] = Field(
        default=None, description="Date/version détectée du document (ex. 'pdf signé le 11/09/2021')"
    )
    qualite_extraction: str = Field(
        default="ok",
        description="ok | ocr_faible | echec_extraction — qualité de l'extraction automatique du texte source",
    )
    nb_articles: int = Field(default=0, description="Nombre d'articles/points extraits en base (table regulatoryarticle)")
    doublon_note: Optional[str] = Field(
        default=None, description="Si ce texte est un doublon fusionné avec un autre fichier, note explicative"
    )
    modifie_manuellement: bool = Field(
        default=False,
        description="Passe à True dès qu'un utilisateur de la plateforme corrige ce texte via l'éditeur (traçabilité "
        "des corrections humaines par rapport à l'extraction automatique d'origine)",
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)
    # Optional (et non default_factory) : cette colonne est ajoutée après coup sur une
    # table (regulatorytext) qui a déjà des lignes en production (le pack des 15 textes
    # déjà seedé) — voir database._add_missing_columns, qui ne sait pas traduire un
    # default_factory Python en DEFAULT SQL. Un type NOT NULL sans DEFAULT ferait échouer
    # l'ALTER TABLE sur les lignes existantes ; Optional=None l'évite proprement.
    updated_at: Optional[datetime] = Field(default=None)

    # --- Ajout du 16/12/2026 : rapprochement entre menus (demande « il faut
    # une clé ID unique à un texte créé afin d'avoir une cohérence et
    # continuité dans la plateforme »). Calculée automatiquement (voir
    # app/reconciliation.py : type de texte + numéro + modification), jamais
    # saisie à la main — sert uniquement à SUGGÉRER un rapprochement avec la
    # bibliothèque documentaire (DocReferenceItem.regulatory_text_id reste le
    # seul lien réellement utilisé par la plateforme, toujours confirmé par
    # un humain).
    cle_canonique: Optional[str] = Field(
        default=None, index=True,
        description="Clé de rapprochement calculée (type de texte + numéro + modification) — jamais un identifiant juridique officiel",
    )


class RegulatoryTextAttachment(SQLModel, table=True):
    """Fichier PDF source réellement rattaché à un RegulatoryText (rubrique 65).

    Demande du 15/12/2026 : « pourriez vous charger ou joindre le fichier pdf
    correspondant à chaque texte ». Jusqu'ici, `RegulatoryText.source_fichier`
    ne conservait que le NOM du fichier (voir routers/regulatory_pack.py,
    endpoint /upload, qui extrait le texte puis supprime le PDF temporaire) —
    les octets du PDF n'étaient jamais persistés. Cette table comble ce manque :
    un seul PDF par texte (le plus récent prévaut), stocké directement en base
    (colonne bytes) plutôt que sur un volume disque séparé, pour rester
    compatible avec le mécanisme d'import en masse au démarrage déjà utilisé
    ailleurs (voir regulatory_pdf_attachment_loader.py).

    Lien explicite uniquement (honnêteté réglementaire, rubrique 53) : un
    `RegulatoryText` sans ligne correspondante ici n'a simplement pas encore de
    PDF joint — jamais de correspondance devinée automatiquement.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    regulatory_text_id: int = Field(foreign_key="regulatorytext.id", index=True, unique=True)
    nom_fichier: str = Field(description="Nom du fichier PDF tel que fourni (affiché et utilisé pour le téléchargement)")
    content_type: str = Field(default="application/pdf")
    taille_octets: int
    contenu: bytes = Field(sa_column=Column(LargeBinary))
    importe_le: datetime = Field(default_factory=datetime.utcnow)


class RegulatoryArticle(SQLModel, table=True):
    """Découpage article par article (ou section/point pour les textes qui n'ont
    pas de structure en articles) d'un RegulatoryText — Niveau 2 du prompt
    initial de l'utilisateur (14/12/2026) : "chaque instruction ou reglement
    doit quand on y clique se presenter également sous format tableau".

    Tout le monde peut lire ; seuls les rôles habilités (voir deps.require_role)
    peuvent créer/modifier — c'est la demande explicite de l'utilisateur :
    "donner la possibilité même plus tard de modifier et corriger les
    contenus". Chaque modification manuelle est historisée dans AuditLog et
    marque `modifie_manuellement=True`.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    regulatory_text_id: int = Field(foreign_key="regulatorytext.id", index=True)
    kind: str = Field(
        default="article",
        description="article | point_numerote | texte_integral | chapitre — nature de la subdivision, "
        "selon la structure réelle du document source (ne jamais forcer un texte sans articles "
        "dans un découpage 'article' trompeur — cf. rubrique honnêteté du corpus BCC)",
    )
    numero: str = Field(description="Ex. '1', '79 bis', 'Point 3', 'CHAPITRE 2', 'Texte intégral'")
    titre_section: Optional[str] = Field(default=None, description="Titre/chapitre/section englobant, si détecté")
    contenu: str = Field(description="Contenu ou obligation — texte extrait, jamais inventé")
    sanction_detectee: bool = Field(
        default=False, description="Détection automatique par mots-clés (amende, peine, sanction...)"
    )
    montant_sanction: Optional[str] = Field(
        default=None, description="Montant/taux de la sanction si chiffré explicitement (Niveau 3 — tarifs)"
    )
    entite_responsable: Optional[str] = Field(
        default=None,
        description="Entité/service responsable — dépend de l'organigramme de l'institution, à renseigner "
        "manuellement via l'éditeur, jamais déduit automatiquement",
    )
    direction_responsable: Optional[str] = Field(default=None, description="Direction responsable — idem, manuel")
    statut_conformite: str = Field(
        default="à évaluer",
        description="à évaluer | conforme | non_conforme | conforme_partiellement — auto-évaluation de "
        "l'institution, jamais déduite automatiquement",
    )
    ordre: int = Field(default=0, description="Ordre d'affichage au sein du texte")
    modifie_manuellement: bool = Field(default=False)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class DocReferenceItem(SQLModel, table=True):
    """Référentiel documentaire de conformité, PAR PAYS (rubrique 65 — demande
    du 15/12/2026 : « menu référentiel documentaire par pays », chargé pour la
    RDC à partir du fichier fourni par l'institution elle-même
    (CIP_Referentiel_documentaire_Conformite_RDC.xlsx, 14/12/2026).

    Données de référence GLOBALES (pas de institution_id), comme RegulatoryText :
    un référentiel documentaire par pays est partagé par toutes les
    institutions d'un même pays, pas propre à une seule banque.

    Ce n'est PAS un corpus de textes déjà extraits (contrairement à
    RegulatoryText/RegulatoryArticle) : c'est un INVENTAIRE DE COLLECTE — la
    liste des référentiels (textes nationaux, normes internationales,
    politiques internes, listes externes, registres...) que la Direction de
    la Conformité doit rechercher, obtenir, vérifier et valider, avec le statut
    d'avancement de cette collecte. Voir le fichier source pour le guide de
    lecture complet (feuille "Synthèse").
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    pays: str = Field(default="RDC", index=True, description="Pays du référentiel — ex. RDC")
    perimetre: str = Field(
        index=True,
        description="Département/cellule CIP concerné : LBC-FTP | Conformité réglementaire | "
        "KYC et Éthique | Pilotage transversal",
    )
    code: str = Field(index=True, description="Identifiant de la ligne dans le fichier source (ex. AML-001)")
    domaine_cellule: str = Field(description="Cadre/cellule au sein du périmètre (ex. 'Cadre LBC/FTP')")
    nature: str = Field(
        description="Texte RDC | Standard / guide | Liste externe | Politique interne | Procédure | "
        "Méthodologie | Registre / modèle | Donnée / preuve | À rechercher"
    )
    portee: str = Field(
        default="interne",
        description="national (texte RDC — BCC, CENAREF, OHADA, ministères) | international (norme de "
        "référence s'appliquant à tous — GAFI, Bâle, Wolfsberg, ISO, ONU, listes de sanctions "
        "étrangères) | interne (politique/procédure propre à la banque) — déduit de l'autorité "
        "lors de l'import, modifiable si l'import initial s'est trompé",
    )
    reference_identifiant: Optional[str] = Field(default=None, description="Ex. 'Loi 22/068 du 27/12/2022'")
    referentiel_document: str = Field(description="Intitulé du référentiel ou document")
    autorite_proprietaire: Optional[str] = Field(default=None, description="Ex. BCC, CENAREF, GAFI, OHADA, ISO...")
    priorite: str = Field(
        default="P2",
        description="P1 (indispensable — priorité de projet, pas qualification juridique) | "
        "P2 (important) | P3 (archives / complément)",
    )
    utilisation_cip: Optional[str] = Field(default=None, description="Usage prévu dans CIP une fois collecté")
    lien_source: Optional[str] = Field(default=None, description="Page officielle ou catalogue — pas toujours un PDF direct")
    verification_reserve: Optional[str] = Field(
        default=None, description="Réserve de vérification — référence repérée ≠ texte intégral contrôlé ≠ vigueur confirmée"
    )

    # --- Champs de suivi de collecte, à renseigner par l'institution ---
    statut_collecte: str = Field(
        default="À rechercher",
        description="À rechercher → À collecter / À élaborer → Reçu → En validation → Validé → Non applicable",
    )
    responsable_designe: Optional[str] = Field(default=None)
    date_validation: Optional[str] = Field(default=None)
    emplacement_observations: Optional[str] = Field(default=None)
    regulatory_text_id: Optional[int] = Field(
        default=None,
        foreign_key="regulatorytext.id",
        description=(
            "Texte correspondant déjà collecté dans le Pack réglementaire RDC "
            "(demande du 16/12/2026 : « cliquer sur une instruction [...] doit "
            "donner la même présentation que dans Pack réglementaire RDC »). "
            "Lien EXPLICITE uniquement, jamais déduit automatiquement d'après "
            "`reference_identifiant` ou `referentiel_document` (honnêteté "
            "réglementaire, rubrique 53) : une entrée de la bibliothèque sans "
            "ce lien n'a simplement pas encore été rapprochée d'un texte "
            "effectivement collecté, même si son statut semble l'indiquer."
        ),
    )

    modifie_manuellement: bool = Field(
        default=False,
        description="Passe à True dès qu'un utilisateur corrige le suivi de collecte — protège ces saisies "
        "humaines d'un ré-import ultérieur du fichier source",
    )

    # --- Ajouts du 16/12/2026 : extraction automatique du contenu (demande
    # « ajouter la possibilité de voir le contenu et/ou articles extraits
    # comme dans Pack réglementaire RDC »). Reprend exactement le pipeline
    # déjà utilisé pour le pack réglementaire (app/ingestion.py) : dès qu'un
    # PDF est joint à une entrée de la bibliothèque (AttachmentsSection), il
    # est automatiquement découpé en articles/sections (table
    # DocReferenceArticle), ou conservé en texte intégral si aucune structure
    # en articles n'est détectée — jamais de contenu inventé (honnêteté
    # réglementaire, rubrique 53).
    nb_articles: int = Field(default=0, description="Nombre d'articles/sections extraits automatiquement du PDF joint")
    qualite_extraction: str = Field(
        default="non_extrait",
        description="non_extrait (aucun PDF joint pour le moment) | ok | ocr_faible | echec_extraction",
    )
    texte_integral: Optional[str] = Field(
        default=None,
        description="Texte intégral extrait du PDF joint, uniquement quand aucune structure en articles "
        "n'a été détectée (sinon le contenu est dans DocReferenceArticle)",
    )
    texte_integral_disponible: bool = Field(default=False)
    source_extraction_attachment_id: Optional[int] = Field(
        default=None,
        description="Pièce jointe (DocReferenceAttachment) à partir de laquelle l'extraction ci-dessus a été faite",
    )

    # --- Ajout du 16/12/2026 : voir le même champ sur RegulatoryText —
    # utilisé par app/reconciliation.py pour suggérer un rapprochement avec
    # un texte déjà collecté dans le Pack réglementaire RDC.
    cle_canonique: Optional[str] = Field(
        default=None, index=True,
        description="Clé de rapprochement calculée (type de texte + numéro + modification) — jamais un identifiant juridique officiel",
    )

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class DocReferenceArticle(SQLModel, table=True):
    """Découpage article par article (ou section/point) d'un PDF joint à une
    entrée de la bibliothèque réglementaire (DocReferenceItem) — même principe
    que RegulatoryArticle pour le pack réglementaire, extrait automatiquement
    via le même pipeline (app/ingestion.py) dès qu'un PDF est joint
    (demande du 16/12/2026).

    Tout le monde peut lire ; seuls les rôles habilités à la bibliothèque
    réglementaire (voir doc_reference.EDIT_ROLES) peuvent corriger le
    contenu — chaque correction manuelle est protégée d'un ré-import ultérieur
    (même règle que pour le pack réglementaire, voir bulk_import_logic.py)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    doc_reference_item_id: int = Field(foreign_key="docreferenceitem.id", index=True)
    kind: str = Field(default="article", description="article | point_numerote | texte_integral | chapitre")
    numero: str = Field(description="Ex. '1', '79 bis', 'Point 3', 'CHAPITRE 2'")
    titre_section: Optional[str] = Field(default=None)
    contenu: str = Field(description="Contenu extrait — jamais inventé")
    sanction_detectee: bool = Field(default=False, description="Détection automatique par mots-clés")
    montant_sanction: Optional[str] = Field(default=None)
    ordre: int = Field(default=0, description="Ordre d'affichage au sein du document")
    modifie_manuellement: bool = Field(default=False)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class DocReferenceAttachment(SQLModel, table=True):
    """Pièce jointe d'une entrée de la bibliothèque réglementaire (demande du
    15/12/2026 : « ajouter une option de joindre le fichier ou le document
    (pdf, word, url, etc.) »).

    Deux natures possibles :
    - "fichier" : le binaire est stocké directement en base (`contenu`) — pas
      d'espace de stockage objet (S3...) provisionné pour ce prototype ; à
      revoir avant un volume de production important (rubrique 57).
    - "lien" : simple URL externe (site officiel, portail BCC/GAFI...), sans
      binaire stocké.

    Plusieurs pièces jointes peuvent coexister sur une même entrée (ex. un
    lien vers la source officielle, puis le PDF réellement reçu une fois
    collecté) — rien n'est remplacé ni écrasé automatiquement.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    doc_reference_item_id: int = Field(foreign_key="docreferenceitem.id", index=True)
    kind: str = Field(description="fichier | lien")
    nom_fichier: Optional[str] = Field(default=None)
    content_type: Optional[str] = Field(default=None)
    taille_octets: Optional[int] = Field(default=None)
    contenu: Optional[bytes] = Field(default=None, sa_column=Column(LargeBinary))
    url: Optional[str] = Field(default=None)
    libelle: Optional[str] = Field(default=None, description="Note facultative — ex. 'copie reçue de la BCC le 10/12'")
    ajoute_par: Optional[str] = Field(default=None, description="Nom de l'utilisateur ayant ajouté la pièce jointe")
    created_at: datetime = Field(default_factory=datetime.utcnow)


class RegulatoryReport(SQLModel, table=True):
    """Calendrier des rapports/déclarations réglementaires périodiques (rubrique
    65 — demande du 15/12/2026 : « considérer le tableau en attache pour les
    rapports réglementaires et afin de permettre les relances automatiques à
    la date souhaitée il y a une colonne sur les emails des personnes
    désignées responsables de ce travail »), chargé depuis
    ListeRapportsReglementaires.xlsx (90 lignes, feuille "Feuil1") fourni par
    l'institution.

    À ne pas confondre avec Obligation (texte de loi à respecter en continu) :
    ici, c'est un ENGAGEMENT DE SOUMISSION PÉRIODIQUE (un retour/état/
    déclaration à envoyer à un organisme à une fréquence et une règle de date
    donnée). Données de référence GLOBALES (pas de institution_id), comme
    DocReferenceItem/RegulatoryText : partagées par toutes les institutions
    d'un même pays — seuls le responsable désigné, l'échéance réelle et le
    suivi de soumission sont propres à l'exploitation de chaque institution,
    et restent modifiables via le suivi de collecte ci-dessous.

    Honnêteté réglementaire (rubrique 53) : `regle_echeance` est la règle
    textuelle d'origine (ex. "10eme jour à dater de la fin du trimestre"),
    jamais réinterprétée automatiquement avec certitude. `prochaine_echeance`
    est une DATE CONCRÈTE que l'institution doit renseigner/ajuster
    elle-même ; à la soumission, la plateforme ne fait que PROPOSER une date
    suivante par un calcul standard à partir de `frequence` (mensuel → +1
    mois, trimestriel → +3 mois, etc.) — proposition à vérifier, jamais
    appliquée aveuglément pour les règles de date complexes.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, description="Identifiant de la ligne dans le fichier source (ex. RR-001)")
    nom_rapport: str = Field(description="Intitulé du rapport/retour (RETURN NAME)")
    organisme_regulateur: str = Field(description="Organisme destinataire — BCC, DGI, CENAREF, DGRK...")
    texte_reference: Optional[str] = Field(default=None, description="Texte réglementaire imposant ce rapport")
    consequence_non_conformite: Optional[str] = Field(default=None, description="Sanction/risque en cas de non-conformité")
    canal: Optional[str] = Field(default=None, description="Canal de transmission — PHYSIQUE, BSA, COURIEL, ISYS-DDR...")
    departement: str = Field(index=True, description="Direction/département porteur du rapport")
    entite: str = Field(default="Head Office", description="Entité/agence concernée")
    frequence: str = Field(description="Journalier | Hebdomadaire | Mensuel | Trimestriel | Semestrielle | Annuel...")
    regle_echeance: Optional[str] = Field(default=None, description="Règle de date d'origine (texte libre, ex. DUE DATE)")
    regulatory_text_id: Optional[int] = Field(
        default=None,
        foreign_key="regulatorytext.id",
        description=(
            "Texte du pack réglementaire RDC correspondant à `texte_reference` "
            "(traçabilité texte source → rapport réglementaire, demande du "
            "15/12/2026 : « le texte de référence doit apparaître sur le "
            "rapport réglementaire avec la possibilité de l'explorer à partir "
            "de cette page »). Lien EXPLICITE uniquement, jamais déduit "
            "automatiquement du texte libre `texte_reference` — les 90 lignes "
            "importées depuis ListeRapportsReglementaires.xlsx n'ont donc "
            "aucun lien tant qu'une personne ne l'a pas renseigné elle-même "
            "(honnêteté réglementaire, rubrique 53)."
        ),
    )

    # --- Suivi d'exploitation, propre à l'institution ---
    email_responsable: Optional[str] = Field(default=None, description="Email de la personne désignée responsable")
    responsable_nom: Optional[str] = Field(default=None)
    prochaine_echeance: Optional[str] = Field(default=None, description="Date ISO (AAAA-MM-JJ) de la prochaine échéance réelle")
    jours_relance: str = Field(
        default="7,1",
        description="Liste de décalages (en jours avant l'échéance) déclenchant une relance, séparés par des virgules. "
        "Ex. '7,1' = une relance à J-7 et une à J-1.",
    )
    date_derniere_soumission: Optional[datetime] = Field(default=None)

    modifie_manuellement: bool = Field(
        default=False,
        description="Passe à True dès qu'un utilisateur corrige le suivi — protège ces saisies humaines d'un ré-import",
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class RegulatoryReportHistory(SQLModel, table=True):
    """Historique des soumissions d'un rapport réglementaire (une ligne par
    cycle marqué « soumis »)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    regulatory_report_id: int = Field(foreign_key="regulatoryreport.id", index=True)
    echeance: Optional[str] = Field(default=None, description="Échéance (date ISO) pour laquelle ce cycle était dû")
    date_soumission: datetime = Field(default_factory=datetime.utcnow)
    commentaire: Optional[str] = Field(default=None)
    soumis_par: Optional[str] = Field(default=None)


class RegulatoryWatchItem(SQLModel, table=True):
    """Veille réglementaire (demande du 16/12/2026 : « développer dans le
    détail » le sous-menu, jusque-là un simple tableau de démonstration codé
    en dur dans le prototype — REGWATCH_SEED).

    Identification en continu des textes, projets de loi et évolutions du
    cadre BCC/CENAREF/GAFI susceptibles d'affecter la conformité de
    l'institution, AVANT qu'ils ne soient (le cas échéant) intégrés au Pack
    réglementaire RDC (une fois le texte définitif collecté et structuré en
    articles) ou au registre des obligations (une fois l'obligation elle-même
    formalisée).

    Donnée de référence PARTAGÉE entre institutions (pas de institution_id),
    comme DocReferenceItem/RegulatoryText : une veille réglementaire nationale
    n'est pas propre à une seule banque.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    date: str = Field(description="Date de l'évènement/texte, en texte libre (ex. '2027-04-09 (à venir)')")
    source: str = Field(index=True, description="Ex. BCC, CENAREF, Assemblée Nationale, Ministère des Finances, GAFI/GABAC")
    titre: str = Field(index=True)
    impact: str = Field(description="Impact préliminaire identifié sur le dispositif de conformité")
    lien: Optional[str] = Field(default=None, description="Lien vers la source d'origine")
    verifie: bool = Field(default=False, description="Vérifié juridiquement sur source primaire (Journal Officiel, bcc.cd, CENAREF...)")
    statut_suivi: str = Field(
        default="À analyser",
        description="À analyser | Analysé — sans impact | Suivi en cours | Intégré au registre des obligations",
    )
    responsable_suivi: Optional[str] = Field(default=None)
    commentaire: Optional[str] = Field(default=None)
    modifie_manuellement: bool = Field(default=False)

    # --- Ajout du 16/12/2026 : plusieurs départements/directions de la banque
    # peuvent être concernés par un même texte de veille, dès maintenant ou
    # seulement à son entrée en vigueur (demande : « ajouter une colonne où on
    # va sélectionner les départements ou directions concernées ou qui le
    # seront à son effectivité »). Stocké en texte simple (plusieurs valeurs
    # séparées par " | ") plutôt qu'une table de liaison, pour rester cohérent
    # avec le reste du prototype (ex. responsable_suivi) — le frontend
    # propose une liste de départements courants, plus un champ libre pour
    # ceux propres à l'institution.
    departements_concernes: Optional[str] = Field(
        default=None,
        description="Départements/directions concernés, séparés par ' | ' (ex. 'LBC/FTP | Juridique')",
    )

    # --- Ajout du 16/12/2026 : beaucoup d'institutions n'ont pas de veille
    # automatisée — possibilité de scanner/joindre directement le texte
    # (projet de loi, instruction publiée...) : reprend le même pipeline
    # d'extraction que le pack réglementaire et la bibliothèque documentaire
    # (app/ingestion.py), avec un découpage qui s'adapte à la structure
    # réellement détectée (article, à défaut chapitre, à défaut page) et un
    # extrait automatique (jamais un résumé interprété — à vérifier et à
    # reformuler par un responsable).
    nb_articles: int = Field(default=0, description="Nombre de sections extraites automatiquement du PDF joint")
    qualite_extraction: str = Field(
        default="non_extrait",
        description="non_extrait (aucun PDF joint) | ok | ocr_faible | echec_extraction",
    )
    type_decoupage: str = Field(
        default="aucun",
        description="aucun | article | chapitre | page — nature du découpage retenu automatiquement",
    )
    texte_integral: Optional[str] = Field(default=None)
    texte_integral_disponible: bool = Field(default=False)
    resume_auto: Optional[str] = Field(
        default=None,
        description="Extrait automatique (début du texte, non reformulé) — jamais affiché comme un résumé validé",
    )
    source_extraction_attachment_id: Optional[int] = Field(default=None)

    # --- Ajout du 16/12/2026 : même clé de rapprochement que RegulatoryText
    # et DocReferenceItem (voir app/reconciliation.py), pour qu'une entrée de
    # veille devenue un texte publié puisse un jour être reliée au même texte
    # dans le pack réglementaire et la bibliothèque documentaire.
    cle_canonique: Optional[str] = Field(
        default=None, index=True,
        description="Clé de rapprochement calculée (type de texte + numéro + modification) — jamais un identifiant juridique officiel",
    )

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class RegulatoryWatchAttachment(SQLModel, table=True):
    """Pièce jointe d'une entrée de veille réglementaire — même principe que
    DocReferenceAttachment (fichier stocké en base, ou simple lien externe).
    Permet de joindre directement un projet de loi, une instruction publiée,
    etc., même sans infrastructure de veille automatisée."""

    id: Optional[int] = Field(default=None, primary_key=True)
    regulatory_watch_item_id: int = Field(foreign_key="regulatorywatchitem.id", index=True)
    kind: str = Field(description="fichier | lien")
    nom_fichier: Optional[str] = Field(default=None)
    content_type: Optional[str] = Field(default=None)
    taille_octets: Optional[int] = Field(default=None)
    contenu: Optional[bytes] = Field(default=None, sa_column=Column(LargeBinary))
    url: Optional[str] = Field(default=None)
    libelle: Optional[str] = Field(default=None)
    ajoute_par: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class RegulatoryWatchArticle(SQLModel, table=True):
    """Découpage automatique (article/chapitre/page) d'un PDF joint à une
    entrée de veille réglementaire — même principe que DocReferenceArticle."""

    id: Optional[int] = Field(default=None, primary_key=True)
    regulatory_watch_item_id: int = Field(foreign_key="regulatorywatchitem.id", index=True)
    kind: str = Field(default="article", description="article | chapitre | page")
    numero: str = Field(description="Ex. '1', 'II', 'Page 3'")
    titre_section: Optional[str] = Field(default=None)
    contenu: str = Field(description="Contenu extrait — jamais inventé")
    sanction_detectee: bool = Field(default=False)
    montant_sanction: Optional[str] = Field(default=None)
    ordre: int = Field(default=0)
    modifie_manuellement: bool = Field(default=False)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class BccCorrespondance(SQLModel, table=True):
    """Relations BCC (demande du 16/12/2026 : « développer dans le détail »
    le sous-menu) — suivi des courriers, requêtes et missions de supervision
    échangés avec la Banque Centrale du Congo.

    Propre à chaque institution (contrairement à la veille réglementaire) :
    la correspondance avec le superviseur concerne la banque elle-même.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    institution_id: int = Field(foreign_key="institution.id", index=True)
    reference: str = Field(index=True, description="Référence BCC ou interne (ex. BCC-2026-114)")
    objet: str
    type_correspondance: str = Field(
        default="Requête",
        description="Requête | Inspection | Mise en demeure | Courrier | Autre",
    )
    date_reception: Optional[str] = Field(default=None)
    echeance_reponse: Optional[str] = Field(default=None, description="Date d'échéance, ou mention libre (ex. 'Clôturée')")
    statut: str = Field(default="En cours", description="En cours | Répondu | Conforme | Non conforme | Clôturée")
    responsable: Optional[str] = Field(default=None)
    observations: Optional[str] = Field(default=None)
    modifie_manuellement: bool = Field(default=False)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class SanctionMeasure(SQLModel, table=True):
    """Mises à l'index & gels (demande du 16/12/2026 : « développer dans le
    détail » le sous-menu) — suivi des mesures de gel (judiciaire,
    administratif) et des inscriptions sur listes de sanctions concernant la
    clientèle de l'institution.

    Propre à chaque institution. Le champ `client_concerne` reste
    volontairement un texte libre et discret (ex. « Dossier confidentiel »,
    une référence interne) : ce prototype ne stocke pas de donnée client
    nominative dans cette table de suivi (rubrique 53 — prudence sur les
    données sensibles).
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    institution_id: int = Field(foreign_key="institution.id", index=True)
    decision: str = Field(index=True, description="Référence de la décision (ex. Gel judiciaire n°2026-77)")
    nature: str = Field(
        default="Gel judiciaire",
        description="Gel judiciaire | Gel administratif | Mise à l'index CENAREF | Sanction internationale (listes GAFI/ONU/UE)",
    )
    client_concerne: str = Field(description="Référence discrète du dossier — jamais de donnée client nominative dans ce prototype")
    autorite_emettrice: Optional[str] = Field(default=None)
    date_decision: Optional[str] = Field(default=None)
    statut_execution: str = Field(
        default="À exécuter",
        description="À exécuter | En cours d'exécution | Exécuté — preuve archivée | Levé",
    )
    preuve_archivee: bool = Field(default=False)
    observations: Optional[str] = Field(default=None)
    modifie_manuellement: bool = Field(default=False)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
