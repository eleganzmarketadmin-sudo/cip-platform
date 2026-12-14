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
from .models import Institution, Obligation, RegulatoryText, User
from .security import hash_password

DEMO_EMAIL = "directeur.conformite@demo-cip.cd"
DEMO_PASSWORD = "ChangeMoi!2026"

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
# avant tout usage de conformité réel. Deux sources divergent sur la date du
# décret fondateur de la CENAREF (07/07/2008 vs 24/09/2008) — signalé tel quel
# plutôt que tranché arbitrairement.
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
    ),
    dict(
        reference="Décret n°08/20 (ou n°08/007 selon les sources)",
        titre="Décret portant organisation et fonctionnement de la Cellule Nationale des Renseignements Financiers (CENAREF)",
        type_texte="décret",
        autorite="Ministère des Finances",
        date_publication="2008 (date exacte à confirmer : le 07/07/2008 ou le 24/09/2008 selon les sources consultées)",
        statut="en_vigueur",
        thematique="CENAREF",
        resume=(
            "Institue la CENAREF comme service public à caractère administratif et technique, doté de la "
            "personnalité juridique, chargé de la collecte, l'analyse et le traitement des déclarations de "
            "soupçon. ATTENTION : les sources publiques trouvées se contredisent sur la date exacte du "
            "décret — à vérifier impérativement auprès du Journal Officiel avant tout usage réglementaire."
        ),
        lien_source="https://www.memoireonline.com/10/19/11076/m_De-prevention--la-detection-et-repression-des-actes-constitutifs-de-blanchiment-de-capitaux-en19.html",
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
    ),
    dict(
        reference="Arrêté ministériel n°137/CAB/ME/MIN/JGS/2024",
        titre="Arrêté du 7 février 2024 relatif à l'organisation des services publics concourant à la LBC/FTP",
        type_texte="arrêté",
        autorite="Ministère des Finances",
        date_publication="2024-02-07",
        statut="en_vigueur",
        thematique="LBC/FTP",
        resume="Précise les attributions, l'organisation et la coordination des services d'enquête, de poursuite et des services publics concourant à la LBC/FTP.",
        lien_source="https://www.fatf-gafi.org/content/dam/fatf-gafi/fsrb-fur/drc-fur-2024.pdf.coredownload.inline.pdf",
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
            "Réforme annoncée par le gouverneur de la BCC : à compter du 9 avril 2027, les paiements en "
            "espèces en devises étrangères pour l'achat de biens et services seront interdits (paiements en "
            "francs congolais, virements, cartes et mobile money restant autorisés). Présentée comme un "
            "levier de traçabilité s'inscrivant dans la modernisation du dispositif LBC/FT. À surveiller de "
            "près : échéance encore future au moment de cette compilation."
        ),
        lien_source="https://www.capmad.com/article/rdc-la-banque-centrale-cale-au-9-avril-2027-linterdiction-des-paiements-cash-en-devises-et-met-les-banques-en-ordre-de-bataille",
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
    ),
]


def run() -> None:
    init_db()
    with Session(engine) as session:
        # --- Pack réglementaire : inséré/mis à jour indépendamment du jeu de
        # données de démonstration, car il ne dépend d'aucune institution.
        existing_pack = session.exec(select(RegulatoryText).where(RegulatoryText.pack == "CIP-REGPACK-CD-1.0")).first()
        regulatory_texts_by_ref = {}
        if not existing_pack:
            for entry in REGULATORY_PACK:
                text = RegulatoryText(pack="CIP-REGPACK-CD-1.0", verifie_juridiquement=False, **entry)
                session.add(text)
                session.flush()
                regulatory_texts_by_ref[entry["reference"]] = text.id
            session.commit()
            print(f"Pack réglementaire RDC chargé : {len(REGULATORY_PACK)} textes (sources publiques, non vérifiés juridiquement).")
        else:
            print("Le pack réglementaire existe déjà — rien à recharger.")
            for text in session.exec(select(RegulatoryText).where(RegulatoryText.pack == "CIP-REGPACK-CD-1.0")).all():
                regulatory_texts_by_ref[text.reference] = text.id

        existing = session.exec(select(Institution).where(Institution.name == "Banque Démonstration RDC")).first()
        if existing:
            print("Le jeu de données de démonstration existe déjà — rien à faire.")
            return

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


if __name__ == "__main__":
    run()
