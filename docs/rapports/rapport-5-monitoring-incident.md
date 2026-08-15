# Rapport 5 — Monitorage applicatif et résolution d'un incident technique

**Certification RNCP37827 — Développeur·euse en intelligence artificielle**
**Candidat :** Joesph Brou · **Projet :** ÉpiScope · **Soutenance :** 20/08/2026 (10 min)
**Compétences couvertes :** C20, C21

---

## 1. Objectif

Ce rapport présente la mise en place de la supervision applicative
d'ÉpiScope (C20), puis détaille la résolution d'un incident technique réel
rencontré pendant le développement (C21), selon la procédure formalisée
dans `docs/runbook-incident.md`.

## 2. Mise en place du monitorage applicatif (C20)

### 2.1 Instrumentation

Les 3 API FastAPI (`api_data`, `api_predict`, `agent`) sont instrumentées
avec `prometheus-fastapi-instrumentator`, exposant chacune un endpoint
`GET /metrics` (nombre de requêtes, latence, taille des réponses) —
vérifié réellement via `TestClient` puis en conditions Docker réelles
(les 3 API confirmées « up » dans les cibles Prometheus).

### 2.2 Prometheus

`monitoring/prometheus/prometheus.yml` : scrape périodique des 3 services.
`monitoring/prometheus/alert_rules.yml` définit 3 règles d'alerte :

| Règle | Déclenchement |
|---|---|
| `ServiceIndisponible` | Un service ne répond plus au scrape `/metrics` |
| `TauxErreurEleve` | > 5 % de réponses 5xx sur une fenêtre de 5 minutes |
| `LatenceElevee` | p95 > 1 seconde sur une fenêtre de 5 minutes |

![Extrait de monitoring/prometheus/alert_rules.yml](screenshots/r5_alerts.png)

### 2.3 Grafana

`monitoring/grafana/provisioning/` : datasource Prometheus
auto-provisionnée, dashboard « ÉpiScope — Vue d'ensemble » (5 panneaux),
JSON/YAML validés.

### 2.4 Healthchecks Docker

`docker-compose.yml` définit un healthcheck par service applicatif
(Python : `urllib.request` sur `/health` ; frontend : `wget --spider`),
combiné à `depends_on: condition: service_healthy` pour garantir un ordre
de démarrage correct (ex. les API n'essaient de contacter PostgreSQL
qu'une fois celui-ci réellement prêt).

### 2.5 Monitoring spécifique au modèle ML (C11, complémentaire)

Prometheus/Grafana couvrent la supervision applicative générique ; le
monitoring de dérive du modèle (Evidently — data drift, dégradation
RMSE/MAPE) est spécifique et détaillé dans le rapport 3.

## 3. Procédure générale de réponse à incident (C21)

Formalisée dans `docs/runbook-incident.md` :

**Détection** (alertes Prometheus → dashboard Grafana → healthchecks
Docker → retours utilisateurs, par ordre de rapidité) → **Triage/diagnostic**
(identifier le service concerné, vérifier les dépendances dans l'ordre,
reproduire en local, consulter `INCIDENTS.md`) → **Mitigation**
(redémarrage ciblé, rollback modèle via le registre versionné,
dégradation contrôlée déjà intégrée aux 3 API) → **Communication** →
**Post-mortem** (entrée `INCIDENTS.md` au gabarit Détection → Diagnostic
→ Correctif → Prévention).

## 4. Résolution d'un incident réel — exemple détaillé

### 4.1 Contexte

Ajout d'une initialisation automatique du schéma PostgreSQL au démarrage
de `backend/api_data/main.py` et `backend/api_predict/main.py`, utile en
local comme pour le smoke-test Docker de la CD (C19).

### 4.2 Détection

`pytest backend/api_data` échoue immédiatement sur **7 tests** avec :

```
sqlalchemy.exc.OperationalError: connection to server at "localhost" ... Connection refused
```

En exploitation réelle, ce même type d'incident se manifeste par l'alerte
`ServiceIndisponible` de Prometheus et un conteneur visible en état
`Restarting` dans `docker compose ps`.

### 4.3 Diagnostic

`TestClient(app)`, utilisé en gestionnaire de contexte
(`with TestClient(app) as test_client:`), déclenche réellement l'événement
de démarrage FastAPI — qui appelait `init_postgres_schema()` ciblant le
**vrai** moteur PostgreSQL, non remplacé par la session SQLite de test.
En production, la cause racine analogue serait : `api_data` tente de se
connecter à PostgreSQL au démarrage (`lifespan`), mais PostgreSQL n'est
pas encore prêt (ou indisponible), et le service échoue à démarrer.

### 4.4 Correctif

- **Dans les tests** : `monkeypatch.setattr(main_module,
  "init_postgres_schema", lambda: None)` dans les fixtures `client` des
  deux suites de tests — le schéma SQLite de test est déjà créé
  séparément par ailleurs.
- **Modernisation à cette occasion** : remplacement du décorateur
  `@app.on_event("startup")` (déprécié) par un gestionnaire `lifespan`
  explicite, plus robuste et plus facilement isolable en test.
- **En exploitation** (scénario production) : vérifier `docker compose ps
  postgres` — si le conteneur est down, le redémarrer d'abord
  (`docker compose up -d postgres`), attendre son healthcheck, puis
  `docker compose restart api_data`.

![Extrait de backend/api_data/main.py — correctif lifespan](screenshots/r5_lifespan_fix.png)

### 4.5 Prévention

- **Structurelle** : le healthcheck PostgreSQL combiné à `depends_on:
  condition: service_healthy` dans `docker-compose.yml` empêche ce cas au
  premier démarrage normal d'un `docker compose up` complet.
- **Méthodologique** : tout événement de démarrage d'application touchant
  une ressource externe réelle (base de données, service tiers) doit être
  neutralisable explicitement dans les tests — ne jamais supposer que les
  overrides de dépendances FastAPI couvrent aussi le cycle de vie de
  l'application (`lifespan`/`on_event`).
- `init_postgres_schema()` est **idempotente** (crée les tables si
  absentes, ne fait rien sinon) : aucune action corrective sur le schéma
  n'est nécessaire lors d'une reprise, seulement remettre PostgreSQL
  disponible.

### 4.6 Impact

Aucun impact utilisateur réel — incident détecté et corrigé avant tout
commit, pendant le développement. A confirmé, une fois corrigé, que le
smoke-test de démarrage réel (utile pour C19) fonctionne comme prévu
quand PostgreSQL est disponible.

## 5. Journal complet des incidents (C21)

Au-delà de l'exemple détaillé ci-dessus, **14 incidents réels** ont été
documentés dans `INCIDENTS.md` sur l'ensemble du projet, chacun selon le
même gabarit Détection → Diagnostic → Correctif → Prévention — parmi
lesquels : ingestion non idempotente, absence de CORS bloquant le
dashboard réel, DuckDB monté en lecture seule dans Docker, tri de
pagination renvoyant des données de 1984, conflit de version cassant
toute la suite de tests, et plusieurs autres détaillés dans les rapports
1, 3 et 4. Ce journal continu a permis de détecter et corriger des bugs
qui n'étaient **invisibles par les tests automatisés seuls**, uniquement
révélés par une exécution en conditions réelles.

## 6. Bilan

| # | Compétence | Preuve principale |
|---|---|---|
| C20 | Surveiller l'application en production | 3 API instrumentées, Prometheus (3 règles d'alerte), Grafana (5 panneaux), healthchecks Docker sur 5 services |
| C21 | Gérer un incident réel | `INCIDENTS.md` (14 incidents réels), `docs/runbook-incident.md` (procédure + exemple concret détaillé ci-dessus) |
