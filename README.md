# CIP — Compliance Intelligence Platform (dépôt de préproduction)

Dépôt de préproduction pour la plateforme CIP (Compliance Intelligence
Platform), destinée à la Direction de la Conformité d'une banque commerciale
en République Démocratique du Congo. Voir `BACKEND.md` pour l'état
d'avancement détaillé et honnête du backend (ce qui est fait / pas fait).

## Structure du dépôt

```
cip-platform/
├── api/                  # Backend FastAPI (API First — réellement testé)
│   ├── app/
│   ├── Dockerfile
│   └── requirements.txt
├── web/
│   ├── prototype/        # Prototype applicatif interne (11 modules, démo)
│   └── site/             # Site institutionnel public
├── docker-compose.yml    # Déploiement local (API + PostgreSQL)
├── railway.json          # Manifeste de déploiement Railway
├── render.yaml           # Manifeste de déploiement Render (API + PostgreSQL)
└── BACKEND.md            # État d'avancement détaillé du backend
```

**Important** : `web/prototype/` et `web/site/` sont des pages HTML
autonomes (React chargé depuis un CDN pour le prototype, aucune dépendance
pour le site). Elles ne sont PAS encore reliées à l'API `api/` — le
prototype utilise encore le stockage local du navigateur pour sa
démonstration (voir le Doc du projet pour le détail des modules connectés ou
non).

## Déployer une préproduction en un clic

### Option A — Railway (recommandé pour un premier test rapide)

1. Sur [railway.app](https://railway.app), **New Project → Deploy from GitHub repo** et choisissez `cip-platform`.
2. Dans les paramètres du service créé, réglez **Root Directory** sur `api`.
3. Ajoutez un plugin **PostgreSQL** au projet (Railway le relie automatiquement via la variable `DATABASE_URL`).
4. Dans les variables d'environnement du service API, ajoutez :
   - `CIP_JWT_SECRET` → une valeur aléatoire longue (jamais la valeur de développement)
   - `CIP_SEED_DEMO` → `true` (uniquement pour voir des données de démonstration sur cette préprod — **à retirer avant tout usage réel**)
5. Railway construit l'image à partir de `api/Dockerfile` et expose une URL publique (`https://....up.railway.app`).

### Option B — Render

1. Sur [render.com](https://render.com), **New → Blueprint**, pointez vers ce dépôt GitHub : Render lit automatiquement `render.yaml` et crée le service API **et** la base PostgreSQL.
2. Vérifiez que `CIP_SEED_DEMO=true` est bien présent si vous voulez des données de démonstration visibles immédiatement.
3. Render construit l'image à partir de `api/Dockerfile` (root dir `api`) et expose une URL publique (`https://....onrender.com`).

### Vérifier le déploiement

Une fois en ligne (quelle que soit l'option) :

```
GET https://<votre-url>/health        → {"status":"ok", ...}
GET https://<votre-url>/docs          → documentation Swagger interactive
POST https://<votre-url>/auth/login   → {"email":"directeur.conformite@demo-cip.cd","password":"ChangeMoi!2026"}
```

(identifiants valables uniquement si `CIP_SEED_DEMO=true` a été activé)

### Site institutionnel et prototype applicatif

Ce ne sont que des fichiers HTML statiques : ils peuvent être déployés
indépendamment de l'API sur Railway (service "static"), Render (Static Site),
GitHub Pages, ou n'importe quel hébergeur statique, en pointant simplement
vers `web/site/` ou `web/prototype/`. Ils continuent, pour l'instant, à
fonctionner en démonstration autonome (sans appeler l'API).

## Limites assumées (rappel)

Ce dépôt est un socle de démarrage réel (backend testé, pack réglementaire
RDC sourcé), pas une plateforme bancaire prête pour la production : pas de
migrations versionnées, pas de MFA, pas de moteurs AML/KYC réels, interface
non encore reliée à l'API. Voir `BACKEND.md` et le Doc du projet pour le
détail complet.
