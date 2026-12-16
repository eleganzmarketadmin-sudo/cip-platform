"""
Jeu de données de démonstration — à ne JAMAIS utiliser en production
(cf. prompt maître, rubrique 53 : "utiliser des données fictives ou
anonymisées pour les démonstrations sauf autorisation expresse").

Crée une institution de démonstration ("Banque Démonstration RDC"), un
administrateur fonctionnel et quelques obligations, pour permettre de tester
l'API de bout en bout (voir README.md).
"""
from sqlmodel import Session, select

from .database import engine, init_db
from .models import (
    BccCorrespondance,
    Institution,
    Obligation,
    RegulatoryText,
    RegulatoryWatchItem,
    SanctionMeasure,
    User,
)
from .security import hash_password

DEMO_EMAIL = "directeur.conformite@demo-cip.cd"
DEMO_PASSWORD = "ChangeMoi!2026"

# ---------------------------------------------------------------------------
# Veille réglementaire — anciennement REGWATCH_SEED, codé en dur côté frontend
# (migré en base le 16/12/2026 : « développer dans le détail » ce sous-menu).
# Repéré le 14-16/12/2026 à partir de sources PUBLIQUES (presse économique
# spécialisée, sites officiels quand accessibles) — non vérifié juridiquement
# sur source primaire (voir le champ `verifie`).
# ---------------------------------------------------------------------------
REGULATORY_WATCH_SEED = [
    dict(date="2027-04-09 (à venir)", source="BCC", titre="Interdiction des paiements en espèces en devises étrangères",
         impact="Échéance à anticiper — virements, cartes et mobile money restent autorisés",
         lien="https://www.capmad.com/article/rdc-la-banque-centrale-cale-au-9-avril-2027-linterdiction-des-paiements-cash-en-devises-et-met-les-banques-en-ordre-de-bataille",
         verifie=False, statut_suivi="Suivi en cours"),
    dict(date="2026-07-08", source="CENAREF", titre="Admission de la CENAREF au Groupe Egmont",
         impact="Échanges facilités avec 170+ cellules de renseignement financier",
         lien="https://www.capmad.com/article/la-cenaref-de-rdc-admise-au-groupe-egmont-pour-intensifier-la-lutte-contre-les-flux-financiers-illicites",
         verifie=False, statut_suivi="Analysé — sans impact"),
    dict(date="2025-12-30", source="Assemblée Nationale", titre="Loi n°25/61 « Loi Katuala » — réforme du cadre prudentiel bancaire",
         impact="Assouplissement des exigences d'actionnariat — à répercuter en gouvernance",
         lien="https://fr.allafrica.com/stories/202602050527.html",
         verifie=False, statut_suivi="À analyser"),
    dict(date="2025-10-29", source="BCC", titre="Instruction n°62 — transport physique de fonds et valeurs",
         impact="Vérifier le dispositif de surveillance des flux de cash",
         lien="https://regalert.today/topics/disclosure/CD",
         verifie=False, statut_suivi="À analyser"),
    dict(date="2026-09-28", source="Assemblée Nationale", titre="Projet de loi anti-corruption — déclaré recevable (pas encore en vigueur)",
         impact="À suivre : changerait le cadre de conformité anti-corruption/KYC-PPE s'il est adopté",
         lien="https://actualite.cd/2026/09/29/lassemblee-nationale-declare-recevable-le-projet-de-loi-portant-lutte-contre-la",
         verifie=False, statut_suivi="Suivi en cours"),
    dict(date="2021-08-09", source="Ministère des Finances", titre="Arrêté n°015/CAB/MIN/FINANCES/2021 — comité de coordination LBC/FTP",
         impact="Seule base identifiée à ce jour pour l'autorité de coordination de l'art. 20 al. 2 de la loi n°22/068",
         lien="https://fatf-gafi.org/content/dam/fatf-gafi/fsrb-fur/GABAC-2eme-RAP-RDC.pdf.coredownload.pdf",
         verifie=False, statut_suivi="Intégré au registre des obligations"),
    dict(date="2023-12-27", source="Ministère des Finances", titre="Stratégie Nationale LBC/FTP et Master Plan 2024-2026",
         impact="Référentiel national à aligner avec le dispositif interne",
         lien="https://www.fatf-gafi.org/content/dam/fatf-gafi/fsrb-fur/drc-fur-2024.pdf.coredownload.inline.pdf",
         verifie=False, statut_suivi="Analysé — sans impact"),
    dict(date="2023-09-05", source="BCC", titre="Instruction n°15 bis (Modif. n°4) — seuil USD 10 000 espèces/au porteur",
         impact="Contrôler les dérogations et la déclaration CENAREF associée",
         lien="https://regalert.today/document/65b4284f-58da-45f2-88dc-cd7107242306/text",
         verifie=False, statut_suivi="Intégré au registre des obligations"),
    dict(date="2022-12-27", source="Assemblée Nationale", titre="Loi n°22/068 — LBC/FTP et prolifération des armes de destruction massive",
         impact="Texte-cadre actuellement en vigueur — base du registre des obligations",
         lien="https://www.financialafrik.com/2023/10/04/tribune-la-nouvelle-dynamique-de-lutte-contre-la-criminalite-financiere-en-rdc/",
         verifie=False, statut_suivi="Intégré au registre des obligations"),
    dict(date="2021-04", source="GAFI/GABAC", titre="Rapport d'évaluation mutuelle RDC — RDC en liste grise depuis le 21/10/2022",
         impact="Suivi des recommandations du GAFI à intégrer au plan de contrôle",
         lien="https://www.fatf-gafi.org/en/countries/detail/Democratic-Republic-of-Congo.html",
         verifie=False, statut_suivi="Suivi en cours"),
]

# ---------------------------------------------------------------------------
# Relations BCC — anciennement 2 lignes codées en dur côté frontend (migré en
# base le 16/12/2026).
# ---------------------------------------------------------------------------
BCC_CORRESPONDANCE_SEED = [
    dict(reference="BCC-2026-114", objet="Demande d'informations — exposition secteur minier",
         type_correspondance="Requête", echeance_reponse="2026-12-20", statut="En cours"),
    dict(reference="BCC-2026-098", objet="Mission de supervision LBC/FTP",
         type_correspondance="Inspection", echeance_reponse="Clôturée", statut="Conforme"),
]

# ---------------------------------------------------------------------------
# Mises à l'index & gels — anciennement 1 ligne codée en dur côté frontend
# (migré en base le 16/12/2026). `client_concerne` reste volontairement
# discret (pas de donnée client nominative dans ce prototype).
# ---------------------------------------------------------------------------
SANCTIONS_INDEX_SEED = [
    dict(decision="Gel judiciaire n°2026-77", nature="Gel judiciaire", client_concerne="Dossier confidentiel",
         statut_execution="Exécuté — preuve archivée", preuve_archivee=True),
]

# ---------------------------------------------------------------------------
# Pack réglementaire RDC — BCC / CENAREF
# ---------------------------------------------------------------------------
# Compilé le 14/12/2026 à partir de sources PUBLIQUES (sites officiels quand
# accessibles, rapports GAFI/GABAC, Journal Officiel via des recueils de
# référence, presse économique spécialisée). Résumés reformulés — jamais une
# copie du texte original (voir app/routers/regulatory_pack.py).
#
# `verifie_juridiquement=False` partout : ce socle doit être confirmé par un
# juriste sur source primaire (bcc.cd, cenaref.cd, Journal Officiel de la RDC)
# avant tout usage de conformité réel.
#
# Références supprimées/renommées entre deux versions de ce pack : une
# référence est la clé d'upsert (voir run() ci-dessous), donc un changement de
# son libellé exact crée un doublon (ancienne ligne orpheline + nouvelle ligne
# corrigée) plutôt qu'une mise à jour en place. Ces anciennes lignes sont
# supprimées explicitement au démarrage, avec traçabilité dans les logs —
# jamais silencieusement (rubrique 53), mais la suppression se justifie ici
# car ce sont des erreurs de référence du pack lui-même, pas des données
# métier d'une institution cliente.
SUPERSEDED_REFERENCES = [
    "Décret n°08/20 (ou n°08/007 selon les sources)",  # remplacée par "Décret n°08/20" (date confirmée)
    "Arrêté ministériel n°137/CAB/ME/MIN/JGS/2024",  # retirée — non confirmée, voir plus bas
]

# Mise à jour du 14/12/2026 (2e passe de recherche) :
#   - Date du décret CENAREF : confirmée à 24/09/2008 par trois sources
#     indépendantes concordantes (mémoires de droit congolais citant les
#     articles 5, 16 et 20 du décret) — l'ambiguïté précédemment signalée
#     (07/07/2008) est levée, niveau_confiance="multi_sources".
#   - La référence "Arrêté ministériel n°137/CAB/ME/MIN/JGS/2024" (ajoutée lors
#     d'une recherche antérieure) N'A PAS PU être retrouvée lors de cette
#     nouvelle recherche : la seule "Arrêté n°137" identifiable dans les
#     recueils de législation congolaise concerne les allocations familiales
#     (2018), sujet sans rapport. Cette référence est probablement erronée —
#     elle est retirée du pack et remplacée par l'Arrêté n°015/CAB/MIN/
#     FINANCES/2021, confirmé par un rapport de suivi GABAC, qui couvre un
#     objet proche (coordination de la réponse nationale aux risques BC/FT).
#     Voir le rapport final transmis à l'utilisateur : texte à faire
#     confirmer/transmettre manuellement si le texte de 2024 existe réellement.
REGULATORY_PACK = [
    dict(
        reference="Loi n°04/016",
        titre="Loi du 19 juillet 2004 portant lutte contre le blanchiment des capitaux et le financement du terrorisme",
        type_texte="loi",
        autorite="Assemblée Nationale",
        date_publication="2004-07-19",
        statut="abrogé",
        thematique="LBC/FTP",
        resume=(
            "Premier cadre légal congolais de LBC/FT : définition de l'infraction de blanchiment, "
            "création de la CENAREF, obligations de vigilance des établissements de crédit. "
            "Très largement remplacée par la loi n°22/068 du 27 décembre 2022, mais son historique "
            "reste pertinent pour comprendre certains textes d'application encore cités (instructions BCC)."
        ),
        lien_source="https://www.droitcongolais.info/EN/files/322.07.04-Loi-du-19-juillet-2004_Blanchimet-des-capitaux.pdf",
        niveau_confiance="source_unique",
    ),
    dict(
        reference="Loi n°22/068",
        titre="Loi du 27 décembre 2022 portant lutte contre le blanchiment de capitaux, le financement du terrorisme et de la prolifération des armes de destruction massive",
        type_texte="loi",
        autorite="Assemblée Nationale",
        date_publication="2022-12-27",
        statut="en_vigueur",
        thematique="LBC/FTP",
        resume=(
            "Texte LBC/FTP actuellement en vigueur, promulgué après l'inscription de la RDC sur la liste "
            "grise du GAFI (21 octobre 2022). Dix titres (contre six dans la loi de 2004) : structures de "
            "lutte, enquêtes et poursuites, prolifération des armes de destruction massive, coopération "
            "internationale. L'article 20 porte sur l'évaluation nationale des risques ; l'article 101 sur "
            "la coopération de la CENAREF avec les autorités d'enquête."
        ),
        lien_source="https://www.financialafrik.com/2023/10/04/tribune-la-nouvelle-dynamique-de-lutte-contre-la-criminalite-financiere-en-rdc/",
        niveau_confiance="multi_sources",
    ),
    dict(
        reference="Loi n°22/069",
        titre="Loi du 27 décembre 2022 relative à l'activité et au contrôle des établissements de crédit",
        type_texte="loi",
        autorite="Assemblée Nationale",
        date_publication="2022-12-27",
        statut="en_vigueur",
        thematique="prudentiel",
        resume="Cadre légal de l'agrément, de l'activité et du contrôle des établissements de crédit en RDC, remplaçant l'ancienne loi n°003/2002 du 2 février 2002 sur le même objet.",
        lien_source="https://doaj.org/article/786d0826f253416685ab63e19935f26a",
        niveau_confiance="multi_sources",
    ),
    dict(
        reference="Loi n°25/61 (Loi Katuala)",
        titre="Loi du 30 décembre 2025 portant réforme du cadre prudentiel bancaire",
        type_texte="loi",
        autorite="Assemblée Nationale",
        date_publication="2025-12-30",
        statut="en_vigueur",
        thematique="prudentiel",
        resume=(
            "Réforme récente et significative du cadre prudentiel bancaire : assouplissement des exigences "
            "d'actionnariat (suppression du quota minimal de 15 %), possibilité pour la BCC d'accorder des "
            "dérogations sur le nombre minimal d'actionnaires. Vise notamment à faciliter les investissements "
            "directs étrangers dans le secteur bancaire congolais."
        ),
        lien_source="https://fr.allafrica.com/stories/202602050527.html",
        niveau_confiance="source_unique",
    ),
    dict(
        reference="Décret n°08/20",
        titre="Décret du 24 septembre 2008 portant organisation et fonctionnement de la Cellule Nationale des Renseignements Financiers (CENAREF)",
        type_texte="décret",
        autorite="Ministère des Finances",
        date_publication="2008-09-24",
        statut="en_vigueur",
        thematique="CENAREF",
        resume=(
            "Institue la CENAREF comme service public à caractère administratif et technique, doté de la "
            "personnalité juridique, chargé de la collecte, l'analyse et le traitement des déclarations de "
            "soupçon ; place la CENAREF sous la tutelle du ministre des Finances (art. 27) et organise son "
            "conseil et son secrétariat exécutif (titre III). Date confirmée par recoupement de plusieurs "
            "sources de doctrine congolaise citant les articles 5, 16 et 20 du décret — l'ambiguïté "
            "précédemment signalée (une source évoquait le 07/07/2008) est levée."
        ),
        lien_source="https://www.memoireonline.com/10/19/11076/m_De-prevention--la-detection-et-repression-des-actes-constitutifs-de-blanchiment-de-capitaux-en19.html",
        niveau_confiance="multi_sources",
    ),
    dict(
        reference="Instruction BCC n°15",
        titre="Instruction aux établissements de crédit et sociétés financières fixant les normes de lutte contre le blanchiment de capitaux, le financement du terrorisme et de la prolifération (modifiée plusieurs fois, dernière modification identifiée : n°3-4, septembre 2023)",
        type_texte="instruction_bcc",
        autorite="BCC",
        date_publication="2023-09-05 (dernière modification identifiée)",
        statut="en_vigueur",
        thematique="LBC/FTP",
        resume="Normes prudentielles LBC/FT applicables aux établissements de crédit et sociétés financières ; impose un questionnaire annuel de conformité LBC/FT couvrant la cartographie des risques, le filtrage des sanctions financières ciblées et un reporting statistique mensuel.",
        lien_source="https://regalert.today/document/8dacb7c4-0463-4747-93f7-05a4ddab9fab",
        niveau_confiance="multi_sources",
    ),
    dict(
        reference="Instruction BCC n°15 bis",
        titre="Instruction relative à la dérogation au seuil de USD 10 000 pour les opérations en espèces ou au porteur",
        type_texte="instruction_bcc",
        autorite="BCC",
        date_publication="2023-09-05 (Modification n°4)",
        statut="en_vigueur",
        thematique="LBC/FTP",
        resume="Encadre les dérogations à l'interdiction de principe des opérations en espèces ou au porteur d'un montant égal ou supérieur à l'équivalent de 10 000 USD, avec obligation de diligence renforcée et de déclaration à la CENAREF pour les opérations dérogatoires autorisées.",
        lien_source="https://regalert.today/document/65b4284f-58da-45f2-88dc-cd7107242306/text",
        niveau_confiance="multi_sources",
    ),
    dict(
        reference="Instruction administrative BCC n°007",
        titre="Instruction relative à l'activité de change manuel en RDC",
        type_texte="instruction_bcc",
        autorite="BCC",
        date_publication="non précisée dans les sources consultées",
        statut="en_vigueur",
        thematique="change",
        resume="Encadre l'activité des bureaux de change manuel ; objet de campagnes de vulgarisation locales (ex. Matadi) aux côtés des instructions n°15 et 15 bis sur la LBC/FT.",
        lien_source="https://acp.cd/economie/matadi-lancement-de-la-campagne-de-vulgarisation-sur-le-blanchiment-des-capitaux/",
        niveau_confiance="source_unique",
    ),
    dict(
        reference="Instruction BCC n°18",
        titre="Instruction sur les conditions d'agrément des établissements de crédit, leur gestion et les modifications de leur situation statutaire",
        type_texte="instruction_bcc",
        autorite="BCC",
        date_publication="non précisée dans les sources consultées",
        statut="en_vigueur",
        thematique="prudentiel",
        resume="Fixe les conditions d'agrément et de gouvernance des établissements de crédit, pertinente pour la vérification de l'habilitation de tout opérateur financier (cf. mises en garde BCC contre les applications de crédit non agréées).",
        lien_source="https://regalert.today/document/f2b585ee-a710-4e5c-89e1-f9cedf63336b/text",
        niveau_confiance="source_unique",
    ),
    dict(
        reference="Instruction BCC n°62",
        titre="Instruction fixant les règles de transport physique de fonds et valeurs en RDC",
        type_texte="instruction_bcc",
        autorite="BCC",
        date_publication="2025-10-29",
        statut="en_vigueur",
        thematique="supervision",
        resume="Encadre le transport physique de fonds et valeurs — pertinent pour la surveillance des flux de cash à haut risque de blanchiment.",
        lien_source="https://regalert.today/topics/disclosure/CD",
        niveau_confiance="multi_sources",
    ),
    dict(
        reference="Stratégie Nationale LBC/FTP 2024-2026",
        titre="Stratégie Nationale de LBC/FTP et Master Plan de mise en œuvre 2024-2026",
        type_texte="stratégie_nationale",
        autorite="Ministère des Finances",
        date_publication="2023-12-27 (lettre d'approbation n°Réf.2839 CAB/MIN/FINANCES/BG/MMC/2023)",
        statut="en_vigueur",
        thematique="LBC/FTP",
        resume="Document-cadre consolidant les politiques nationales de LBC/FTP en fonction des risques identifiés ; mis en œuvre avec l'appui du COLUB (Comité de Lutte contre le Blanchiment, créé en 2008) sous l'autorité du CILB.",
        lien_source="https://www.fatf-gafi.org/content/dam/fatf-gafi/fsrb-fur/drc-fur-2024.pdf.coredownload.inline.pdf",
        niveau_confiance="source_unique",
    ),
    dict(
        reference="Arrêté n°015/CAB/MIN/FINANCES/2021",
        titre="Arrêté du 9 août 2021 portant création et organisation d'un comité en matière de LBC/FTP",
        type_texte="arrêté",
        autorite="Ministère des Finances",
        date_publication="2021-08-09",
        statut="en_vigueur",
        thematique="LBC/FTP",
        resume=(
            "Texte antérieur à la loi n°22/068, cité par un rapport de suivi GABAC comme la seule base "
            "existante, avant cette loi, pour désigner une autorité de coordination de la réponse nationale "
            "aux risques BC/FT — le même rapport note que la RDC n'a toujours pas produit de texte "
            "d'application spécifique de l'article 20 alinéa 2 de la loi n°22/068 sur ce point précis."
        ),
        lien_source="https://fatf-gafi.org/content/dam/fatf-gafi/fsrb-fur/GABAC-2eme-RAP-RDC.pdf.coredownload.pdf",
        niveau_confiance="source_unique",
    ),
    dict(
        reference="Loi n°06/014",
        titre="Loi du 12 juin 2006 autorisant la ratification de la Convention des Nations Unies contre la corruption",
        type_texte="loi",
        autorite="Assemblée Nationale",
        date_publication="2006-06-12",
        statut="en_vigueur",
        thematique="anti-corruption",
        resume="Ratifie pour la RDC la Convention des Nations Unies contre la corruption (UNCAC) — base du cadre international auquel se rattache la lutte anti-corruption congolaise, pertinente pour les diligences KYC liées aux personnes politiquement exposées (PPE).",
        lien_source="https://info.anti-corruption.org/wp-content/uploads/2026/02/DRC-High-Level-Statement.pdf",
        niveau_confiance="source_unique",
    ),
    dict(
        reference="Loi n°16/029",
        titre="Loi du 8 novembre 2016 autorisant la ratification de la Convention de l'Union Africaine sur la prévention et la lutte contre la corruption",
        type_texte="loi",
        autorite="Assemblée Nationale",
        date_publication="2016-11-08",
        statut="en_vigueur",
        thematique="anti-corruption",
        resume="Ratifie pour la RDC la convention de l'Union Africaine sur la prévention et la lutte contre la corruption, complétant le cadre international de référence (UNCAC + convention UA).",
        lien_source="https://info.anti-corruption.org/wp-content/uploads/2026/02/DRC-High-Level-Statement.pdf",
        niveau_confiance="source_unique",
    ),
    dict(
        reference="Projet de loi anti-corruption (RDC)",
        titre="Projet de loi portant lutte contre la corruption — en cours d'adoption",
        type_texte="loi",
        autorite="Assemblée Nationale",
        date_publication="Adopté en Conseil des ministres le 26/06/2026 ; déclaré recevable par l'Assemblée Nationale le 28/09/2026",
        statut="projet_de_loi",
        thematique="anti-corruption",
        resume=(
            "PAS ENCORE EN VIGUEUR à la date de cette compilation (14/12/2026) : simple projet de loi, porté "
            "par le ministère de la Justice et l'Agence de Prévention et de Lutte contre la Corruption (APLC), "
            "actuellement en examen à l'Assemblée Nationale. Couvrirait notamment la prévention et la "
            "transparence, les organes de lutte anti-corruption, les infractions et sanctions, la protection "
            "des lanceurs d'alerte, la coopération internationale et le recouvrement des avoirs. À RE-VÉRIFIER "
            "PÉRIODIQUEMENT : son adoption définitive changerait significativement le cadre de conformité."
        ),
        lien_source="https://actualite.cd/2026/09/29/lassemblee-nationale-declare-recevable-le-projet-de-loi-portant-lutte-contre-la",
        niveau_confiance="multi_sources",
    ),
    dict(
        reference="Instruction BCC n°53",
        titre="Instruction sur les conditions d'agrément des sociétés de financement, leurs dirigeants et modifications de leur statut",
        type_texte="instruction_bcc",
        autorite="BCC",
        date_publication="2023-08-15",
        statut="en_vigueur",
        thematique="prudentiel",
        resume="Fixe les conditions d'agrément et de gouvernance des sociétés de financement (hors établissements de crédit stricto sensu) — pertinente pour la vérification d'habilitation de ce type d'acteur financier dans le cadre KYC fournisseurs/partenaires.",
        lien_source="https://regalert.today/document/5b2da814-7f47-40f5-9de5-ebbe4672c7e5",
        niveau_confiance="source_unique",
    ),
    dict(
        reference="Instruction BCC n°61",
        titre="Instruction relative aux bureaux d'information sur le crédit — conditions d'agrément et d'autorisation préalable",
        type_texte="instruction_bcc",
        autorite="BCC",
        date_publication="2025-05-27",
        statut="en_vigueur",
        thematique="prudentiel",
        resume="Encadre l'agrément des bureaux d'information sur le crédit (centrales de risques privées) en RDC — pertinent pour tout usage de données de solvabilité externes dans les processus KYC/octroi de crédit.",
        lien_source="https://regalert.today/topics/aml/CD",
        niveau_confiance="source_unique",
    ),
    dict(
        reference="Réforme BCC — interdiction cash devises",
        titre="Interdiction des paiements en espèces en devises étrangères pour l'achat de biens et services",
        type_texte="instruction_bcc",
        autorite="BCC",
        date_publication="Entrée en vigueur annoncée pour le 9 avril 2027",
        statut="à_venir",
        thematique="change",
        resume=(
            "Réforme issue d'une résolution du Comité de Politique Monétaire (CPM) de la BCC, annoncée par le "
            "gouverneur André Wameso : à compter du 9 avril 2027, les paiements en espèces en devises "
            "étrangères pour l'achat de biens et services seront interdits (paiements en francs congolais, "
            "virements, cartes bancaires, terminaux de paiement et mobile money restant autorisés). La "
            "détention privée de devises, en espèces ou sur compte, n'est pas remise en cause. Présentée "
            "comme une mesure de traçabilité des flux et de lutte contre le blanchiment. À surveiller de "
            "près : échéance encore future au moment de cette compilation (14/12/2026)."
        ),
        lien_source="https://www.capmad.com/article/rdc-la-banque-centrale-cale-au-9-avril-2027-linterdiction-des-paiements-cash-en-devises-et-met-les-banques-en-ordre-de-bataille",
        niveau_confiance="multi_sources",
    ),
    dict(
        reference="GABAC/GAFI — Évaluation mutuelle RDC",
        titre="Rapport d'évaluation mutuelle RDC (avril 2021) et rapports de suivi (dont 2024)",
        type_texte="évaluation_internationale",
        autorite="GAFI/GABAC",
        date_publication="2021-04 (rapport initial), suivis en 2024",
        statut="suivi_international",
        thematique="LBC/FTP",
        resume=(
            "La RDC est sous surveillance renforcée du GAFI (liste grise) depuis le 21 octobre 2022. Les "
            "rapports de suivi notent des progrès (adoption de la loi n°22/068, stratégie nationale "
            "2024-2026) mais aussi des lacunes persistantes, notamment l'absence de texte d'application "
            "désignant l'autorité de coordination de la réponse nationale aux risques (art. 20 al. 2)."
        ),
        lien_source="https://www.fatf-gafi.org/en/countries/detail/Democratic-Republic-of-Congo.html",
        niveau_confiance="multi_sources",
    ),
    dict(
        reference="CENAREF — Admission au Groupe Egmont",
        titre="Admission officielle de la CENAREF au sein du Groupe Egmont",
        type_texte="évaluation_internationale",
        autorite="CENAREF",
        date_publication="2026-07-08 (plénière du Groupe Egmont)",
        statut="en_vigueur",
        thematique="CENAREF",
        resume="La CENAREF a été admise au Groupe Egmont (réseau mondial des cellules de renseignement financier) lors de la plénière du 8 juillet 2026, lui permettant d'échanger des renseignements financiers de manière sécurisée avec plus de 170 cellules homologues dans le monde.",
        lien_source="https://www.capmad.com/article/la-cenaref-de-rdc-admise-au-groupe-egmont-pour-intensifier-la-lutte-contre-les-flux-financiers-illicites",
        niveau_confiance="multi_sources",
    ),
]


def run() -> None:
    init_db()
    with Session(engine) as session:
        # --- Pack réglementaire : upsert PAR RÉFÉRENCE (pas par bloc), pour que
        # les corrections et ajouts d'une mise à jour ultérieure du code
        # (nouvelle recherche, référence corrigée) soient appliqués même si le
        # pack existait déjà en base — contrairement à une logique "skip si le
        # pack existe", qui aurait figé les données au premier déploiement.
        regulatory_texts_by_ref = {}
        inserted, updated = 0, 0
        for entry in REGULATORY_PACK:
            existing_text = session.exec(
                select(RegulatoryText).where(
                    RegulatoryText.pack == "CIP-REGPACK-CD-1.0",
                    RegulatoryText.reference == entry["reference"],
                )
            ).first()
            if existing_text:
                for key, value in entry.items():
                    setattr(existing_text, key, value)
                session.add(existing_text)
                session.flush()
                regulatory_texts_by_ref[entry["reference"]] = existing_text.id
                updated += 1
            else:
                text = RegulatoryText(pack="CIP-REGPACK-CD-1.0", verifie_juridiquement=False, **entry)
                session.add(text)
                session.flush()
                regulatory_texts_by_ref[entry["reference"]] = text.id
                inserted += 1
        # Références d'une version antérieure qui n'existent plus dans
        # REGULATORY_PACK (ex. l'Arrêté 137 retiré car non confirmé) : on les
        # laisse en base par prudence (rubrique 53 : ne jamais supprimer
        # silencieusement une donnée métier) mais on les signale clairement.
        current_refs = {e["reference"] for e in REGULATORY_PACK}
        orphans = session.exec(
            select(RegulatoryText).where(RegulatoryText.pack == "CIP-REGPACK-CD-1.0")
        ).all()
        removed = []
        for t in orphans:
            if t.reference in SUPERSEDED_REFERENCES:
                removed.append(t.reference)
                session.delete(t)
        stale = [t.reference for t in orphans if t.reference not in current_refs and t.reference not in SUPERSEDED_REFERENCES]
        session.commit()
        print(f"Pack réglementaire RDC : {inserted} texte(s) ajouté(s), {updated} mis à jour.")
        if removed:
            print(f"  Références obsolètes supprimées (remplacées par une version corrigée) : {removed}")
        if stale:
            print(f"  ATTENTION — références présentes en base mais retirées du code source (à vérifier manuellement) : {stale}")

        existing = session.exec(select(Institution).where(Institution.name == "Banque Démonstration RDC")).first()
        if existing:
            institution = existing
        else:
            institution = Institution(name="Banque Démonstration RDC", country_code="CD")
            session.add(institution)
            session.commit()
            session.refresh(institution)

            admin = User(
                institution_id=institution.id,
                email=DEMO_EMAIL,
                hashed_password=hash_password(DEMO_PASSWORD),
                full_name="Directeur de la Conformité (démonstration)",
                role="admin_fonctionnel",
            )
            session.add(admin)

            # Les obligations de démonstration sont désormais tracées jusqu'à un
            # texte réel du pack réglementaire (regulatory_text_id), au lieu d'une
            # mention générique ("Loi RDC").
            for ref, texte, autorite, direction, criticite, statut, source_ref in [
                ("OB-001", "Mise en œuvre du questionnaire annuel de conformité LBC/FT (Instruction BCC n°15)", "BCC", "LBC/FTP", "Élevée", "Conforme", "Instruction BCC n°15"),
                ("OB-002", "Respect du seuil de USD 10 000 sur les opérations en espèces ou au porteur", "BCC", "LBC/FTP", "Élevée", "Non conforme", "Instruction BCC n°15 bis"),
                ("OB-003", "Mise à jour de l'évaluation nationale des risques BC/FT (art. 20 Loi n°22/068)", "Assemblée Nationale", "Conformité réglementaire", "Moyenne", "En retard", "Loi n°22/068"),
                ("OB-004", "Anticipation de l'interdiction des paiements cash en devises étrangères (échéance 09/04/2027)", "BCC", "Conformité réglementaire", "Moyenne", "En analyse", "Réforme BCC — interdiction cash devises"),
            ]:
                session.add(
                    Obligation(
                        institution_id=institution.id,
                        reference=ref,
                        texte=texte,
                        autorite=autorite,
                        direction=direction,
                        criticite=criticite,
                        statut=statut,
                        regulatory_text_id=regulatory_texts_by_ref.get(source_ref),
                    )
                )
            session.commit()
            print("Jeu de données de démonstration créé.")
            print(f"  Institution : {institution.name} (id={institution.id})")
            print(f"  Connexion   : {DEMO_EMAIL} / {DEMO_PASSWORD}")

        # --- Veille réglementaire / Relations BCC / Mises à l'index & gels ---
        # upsert PAR CLÉ NATURELLE (même principe que le pack réglementaire plus
        # haut), pour s'appliquer même après le tout premier déploiement (ces
        # trois sous-menus n'existaient pas encore à la création de
        # l'institution de démonstration — demande du 16/12/2026).
        watch_added = 0
        for w in REGULATORY_WATCH_SEED:
            if session.exec(select(RegulatoryWatchItem).where(RegulatoryWatchItem.titre == w["titre"])).first():
                continue  # ne jamais écraser une correction/un suivi déjà saisi par un utilisateur
            session.add(RegulatoryWatchItem(**w))
            watch_added += 1

        bcc_added = 0
        for b in BCC_CORRESPONDANCE_SEED:
            if session.exec(
                select(BccCorrespondance).where(
                    BccCorrespondance.institution_id == institution.id,
                    BccCorrespondance.reference == b["reference"],
                )
            ).first():
                continue
            session.add(BccCorrespondance(institution_id=institution.id, **b))
            bcc_added += 1

        sanctions_added = 0
        for s in SANCTIONS_INDEX_SEED:
            if session.exec(
                select(SanctionMeasure).where(
                    SanctionMeasure.institution_id == institution.id,
                    SanctionMeasure.decision == s["decision"],
                )
            ).first():
                continue
            session.add(SanctionMeasure(institution_id=institution.id, **s))
            sanctions_added += 1

        session.commit()
        if watch_added or bcc_added or sanctions_added:
            print(
                f"Veille réglementaire : {watch_added} nouvelle(s) entrée(s). "
                f"Relations BCC : {bcc_added}. Mises à l'index & gels : {sanctions_added}."
            )
        elif existing:
            print("Le jeu de données de démonstration existe déjà — rien à faire de plus.")


if __name__ == "__main__":
    run()
