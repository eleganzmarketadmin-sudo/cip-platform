# CIP — Socle serveur (backend) — Phase 1-2

Ce dossier contient le **début réel** du backend centralisé de la Compliance
Intelligence Platform (CIP), conformément à la Partie XII du prompt maître
(rubriques 56-74 : architecture multiplateforme, API First, éditeur
multi-institutions).

Ce n'est **pas** une maquette : le code ci-dessous est un serveur API
fonctionnel (FastAPI + base de données réelle), testé de bout en bout
(connexion, création/mise à jour d'obligations, journal d'audit, isolation par
institution). Il correspond au début des étapes 1 et 2 de la rubrique 72
("architecture, modèle de données, sécurité" puis "backend centralisé et
fondations d'isolation des institutions").

## Ce qui est réellement fait (testé le 14/12/2026)

- API FastAPI avec documentation OpenAPI/Swagger automatique (`/docs`).
- Modèle de données réel (institutions, utilisateurs, obligations, journal
  d'audit) via SQLModel, compatible SQLite (dev/test) et PostgreSQL
  (production, via `docker-compose.yml`).
- Authentification par email/mot de passe avec jeton JWT, mots de passe
  hachés (PBKDF2-SHA256).
- Isolation multi-institutions : chaque requête est filtrée par
  l'institution du porteur du jeton — jamais par un identifiant transmis
  librement par le client (rubrique 65). Vérifié par un test manuel (401 sans
  jeton, obligations d'une autre institution invisibles).
- Registre des obligations réglementaires en CRUD réel (liste filtrable,
  création, mise à jour), avec écriture automatique dans le journal d'audit à
  chaque action (rubrique 36/45).
- **Pack réglementaire RDC — BCC/CENAREF** (`GET /regulatory-pack`, nouveau le
  14/12/2026) : 15 textes compilés à partir de sources PUBLIQUES (GAFI/GABAC,
  presse économique spécialisée, recueils de textes officiels) — lois LBC/FTP
  (2004 et 2022), loi bancaire Katuala (déc. 2025), instructions BCC (n°15,
  15 bis, 007, 18, 62), décret CENAREF, stratégie nationale 2024-2026, réforme
  à venir sur le cash en devises (09/04/2027), statut GAFI de la RDC, admission
  CENAREF au Groupe Egmont. Chaque obligation du registre de démonstration est
  désormais reliée (`regulatory_text_id`) à son texte source réel. **Chaque
  entrée porte `verifie_juridiquement: false` : c'est une aide à la veille, pas
  une base juridique certifiée — à faire confirmer par un juriste sur source
  primaire (bcc.cd, cenaref.cd, Journal Officiel) avant tout usage réel.**
- Centre d'administration éditeur minimal (liste des institutions), séparé
  des routes métier et réservé aux rôles `admin_technique` /
  `admin_fonctionnel` (rubrique 67 — séparation admin-éditeur / admin-banque).
- `docker-compose.yml` pour un déploiement de référence (API + PostgreSQL).
- Jeu de données de démonstration strictement fictif (`app/seed.py`),
  jamais à utiliser tel quel en production.

## Ce qui N'EST PAS fait — à ne jamais présenter comme opérationnel

Conformément à la rubrique 53 (interdiction des fonctionnalités fictives),
voici ce qui reste à construire avant toute exploitation bancaire réelle :

- Les moteurs métier eux-mêmes (Transaction Monitoring, Sanctions Screening,
  CENAREF, KYC/CDD/EDD, cartographie des risques, etc.) : seul le registre des
  obligations a été relié à une vraie base de données. Le reste des écrans du
  prototype d'interface (livré précédemment) utilise encore des données
  statiques côté navigateur.
- Les migrations de schéma versionnées (Alembic ou équivalent) — ce socle
  utilise `create_all()`, suffisant pour le développement, pas pour la
  production.
- L'authentification forte / MFA / SSO d'entreprise (rubrique 45/68) — seule
  une authentification email/mot de passe de base existe ici.
- Toute connexion à un Core Banking System, une liste de sanctions officielle,
  ou CENAREF.
- Les applications Desktop, Android/iOS et le site institutionnel (rubriques
  58-62) — non commencés à ce stade.
- Les tests de sécurité indépendants, tests d'isolation renforcés et tests de
  charge exigés avant commercialisation (rubrique 74).
- Aucun compte développeur (Apple, Google Play), certificat de signature ou
  compte cloud n'a été fourni à ce jour : rien n'a donc été publié ou déployé
  nulle part. Cette brique reste entièrement locale à cet environnement de
  travail.

## Faire tourner ce socle en local (développement)

```bash
cd api
python3 -m venv .venv && source .venv/bin/activate
pip install fastapi "uvicorn[standard]" sqlmodel pydantic passlib pyjwt python-multipart
python3 -m app.seed          # crée une institution et un utilisateur de démonstration
uvicorn app.main:app --reload
# Documentation interactive : http://127.0.0.1:8000/docs
# Identifiants de démonstration affichés par app/seed.py
```

## Faire tourner avec PostgreSQL (recette)

```bash
docker compose up --build
```

(nécessite Docker ; non testé dans cet environnement de travail faute de
démon Docker actif ici — le code a en revanche été validé avec succès en
SQLite local, voir ci-dessus.)

## Prochaine étape recommandée

Relier progressivement le prototype d'interface déjà livré
(`CIP — Compliance Intelligence Platform`) à cette API, module par module, en
commençant par le registre des obligations (déjà prêt côté serveur), avant
d'étendre le backend aux moteurs AML/KYC conformément à l'ordre de
développement de la rubrique 72.
