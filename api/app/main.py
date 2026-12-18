from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from .config import settings
from .database import init_db
from .routers import (
    auth,
    obligations,
    audit,
    institutions,
    regulatory_pack,
    articles,
    bulk_import,
    users,
    doc_reference,
    doc_reference_articles,
    regulatory_reports,
    regulatory_watch,
    regulatory_watch_articles,
    bcc_relations,
    sanctions_index,
)

app = FastAPI(
    title=f"{settings.product_name} — API",
    description=(
        "Socle serveur API First de CIP (rubrique 57 du prompt maître). "
        "Point de départ réel du backend centralisé — à compléter avec les "
        "moteurs AML, screening, KYC, CENAREF, etc. avant toute exploitation "
        "bancaire (voir README.md pour l'état d'avancement honnête)."
    ),
    version="0.1.0-dev",
)

# CORS ouvert pour le développement local uniquement. En production, restreindre
# strictement aux origines des interfaces officielles (web, PWA) — rubrique 45.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(obligations.router)
app.include_router(audit.router)
app.include_router(institutions.router)
app.include_router(regulatory_pack.router)
app.include_router(articles.router)
app.include_router(bulk_import.router)
app.include_router(users.router)
app.include_router(doc_reference.router)
app.include_router(doc_reference_articles.router)
app.include_router(regulatory_reports.router)
app.include_router(regulatory_watch.router)
app.include_router(regulatory_watch_articles.router)
app.include_router(bcc_relations.router)
app.include_router(sanctions_index.router)


@app.on_event("startup")
def on_startup():
    init_db()

    # Rapprochement entre menus (demande du 16/12/2026 : « il faut une clé ID
    # unique à un texte créé afin d'avoir une cohérence et continuité dans la
    # plateforme ») — calcule `cle_canonique` pour toute ligne qui ne l'a pas
    # encore (colonne neuve ajoutée par _add_missing_columns ci-dessus, ou
    # entrée créée depuis l'interface). PAS gardé par une variable
    # d'environnement à usage unique comme les imports en masse ci-dessous :
    # exécuté à chaque démarrage, pour rester à jour, mais sans coût notable
    # (quelques centaines de lignes). Voir app/reconciliation.py.
    from .database import engine as _engine
    from .reconciliation import backfill_canonical_keys, backfill_inherited_content
    from sqlmodel import Session as _Session

    with _Session(_engine) as _session:
        backfill_canonical_keys(_session)
        # Retour du 18/12/2026 : « il ne faut pas attendre qu'on attache le
        # pdf au moment où il a déjà été chargé [...] il faut ramener les
        # infos » — pour toute entrée de la bibliothèque déjà reliée à un
        # texte du pack réglementaire (lien confirmé avant ce correctif, ou
        # fait manuellement) mais encore sans pièce jointe ni article
        # extrait, rapatrie maintenant ce contenu déjà réellement collecté
        # côté pack. Exécuté à chaque démarrage comme le rapprochement
        # ci-dessus — pas seulement lors d'un import ponctuel — pour couvrir
        # aussi les liens déjà en base en production.
        backfill_inherited_content(_session)

    if settings.seed_demo_on_startup:
        # Déploiement préprod de test uniquement (CIP_SEED_DEMO=true) : charge
        # le pack réglementaire RDC et l'institution de démonstration. Ne
        # JAMAIS activer cette variable sur un environnement avec de vraies
        # données bancaires (rubrique 53).
        from .seed import run as seed_run

        seed_run()

    if settings.run_bulk_import_bcc:
        # Déclenché une fois par la variable d'environnement
        # CIP_RUN_BULK_IMPORT_BCC=true, pour pousser dans la base réelle le
        # corpus BCC déjà extrait manuellement le 14/12/2026 (105 PDF sources :
        # répertoire thématique, fiches par article, tarifs/sanctions,
        # codification du change 2024) — demande explicite de l'utilisateur :
        # "Merci de passer à la plateforme pousser tout [...]". Idempotent
        # (upsert par pack+reference, voir bulk_import_logic.py) : laisser la
        # variable active ne duplique rien à un redémarrage suivant, mais elle
        # doit être désactivée une fois l'import confirmé pour ne pas relire
        # inutilement ~2,5 Mo de JSON à chaque démarrage.
        from .bulk_import_bcc_loader import run as load_bcc_corpus

        load_bcc_corpus()

    if settings.run_bulk_import_doc_reference:
        # Déclenché une fois par CIP_RUN_BULK_IMPORT_DOCREF=true : charge le
        # référentiel documentaire RDC (228 lignes, 4 périmètres) fourni par
        # l'institution le 14/12/2026 — demande explicite du 15/12/2026 :
        # "mettre en place un menu référentiel documentaire par pays [...]
        # utiliser le tableau en attache pour la RDC". Idempotent (upsert par
        # pays+périmètre+code, voir doc_reference_loader.py) : désactiver la
        # variable une fois l'import confirmé.
        from .doc_reference_loader import run as load_doc_reference

        load_doc_reference()

    if settings.run_bulk_import_regulatory_reports:
        # Déclenché une fois par CIP_RUN_BULK_IMPORT_RAPPORTS=true : charge le
        # calendrier des rapports réglementaires RDC (90 lignes) fourni par
        # l'institution le 15/12/2026 — demande explicite : "considérer le
        # tableau en attache pour les rapports réglementaires [...]". Idempotent
        # (upsert par code, voir regulatory_report_loader.py) : désactiver la
        # variable une fois l'import confirmé.
        from .regulatory_report_loader import run as load_regulatory_reports

        load_regulatory_reports()

    if settings.run_bulk_import_pdf_attachments:
        # Déclenché une fois par CIP_RUN_BULK_IMPORT_PDF_ATTACHMENTS=true :
        # joint aux textes du pack BCC déjà cataloguées (voir
        # bulk_import_bcc_loader.py) les PDF sources réels eux-mêmes, commités
        # dans app/data/regulatory_pdf_attachments/ — demande explicite du
        # 15/12/2026 : "charger ou joindre le fichier pdf correspondant à
        # chaque texte [...] en accedant au même emplacement local sur la
        # machine [...] l'idée étant d'éviter de le faire un à un". Idempotent
        # (voir regulatory_pdf_attachment_loader.py : ignore un fichier déjà
        # joint de même taille) : désactiver la variable une fois l'import
        # confirmé pour ne pas relire ~300 Mo de PDF à chaque démarrage.
        from .regulatory_pdf_attachment_loader import run as load_pdf_attachments

        load_pdf_attachments()


@app.get("/health", tags=["Santé"])
def health():
    return {"status": "ok", "product": settings.product_name}


@app.get("/", include_in_schema=False)
def root():
    # Cette API n'a pas de page d'accueil : on redirige vers la documentation
    # interactive, qui est le vrai point d'entrée pour explorer ou tester.
    return RedirectResponse(url="/docs")
