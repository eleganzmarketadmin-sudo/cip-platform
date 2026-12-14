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
    created_at: datetime = Field(default_factory=datetime.utcnow)
