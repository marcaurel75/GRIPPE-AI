# Runbook incident (C21)

Procédure de réponse à un incident en exploitation, et un exemple concret
issu d'un incident réel rencontré pendant le développement (voir
`INCIDENTS.md` pour le journal complet).

## 1. Procédure générale

### 1.1 Détection

Sources de détection, par ordre de rapidité :

1. **Alertes Prometheus** (`monitoring/prometheus/alert_rules.yml`, onglet
   Alerts de Prometheus, http://localhost:9090/alerts) :
   - `ServiceIndisponible` — un service ne répond plus au scrape `/metrics`
   - `TauxErreurEleve` — plus de 5 % de réponses 5xx sur 5 minutes
   - `LatenceElevee` — p95 > 1s sur 5 minutes
2. **Dashboard Grafana** (`monitoring/grafana/`,
   http://localhost:3001, dashboard "ÉpiScope — Vue d'ensemble") — lecture
   visuelle des mêmes signaux, utile pour confirmer une tendance avant
   qu'elle ne déclenche une alerte.
3. **Healthchecks Docker** (`docker-compose.yml`, `docker compose ps`) —
   un service marqué `unhealthy` indique un problème de démarrage ou de
   dépendance (le plus souvent PostgreSQL).
4. **Retours utilisateurs** (dashboard, chat) — un message d'erreur visible
   dans le frontend (`ForecastPanel`, `ChatPanel` affichent les erreurs API
   explicitement plutôt que de les masquer).

### 1.2 Triage / Diagnostic

1. Identifier le(s) service(s) concerné(s) : `docker compose ps`, logs
   (`docker compose logs -f <service>`).
2. Vérifier les dépendances dans l'ordre : PostgreSQL (`pg_isready`, ou
   `docker compose logs postgres`) → API concernée → services qui en
   dépendent (l'agent dépend de `api_data`/`api_predict`, le frontend de
   tout le monde).
3. Reproduire en local si possible (`pytest`, ou appel direct à l'endpoint
   en échec avec `curl`).
4. Consulter `INCIDENTS.md` : l'incident a peut-être déjà été rencontré et
   documenté (détection → diagnostic → correctif → prévention).

### 1.3 Mitigation

- Redémarrage ciblé : `docker compose restart <service>` (résout les
  incidents transitoires — perte de connexion réseau, état mémoire corrompu).
- Rollback modèle : si une version de modèle fraîchement promue dégrade la
  qualité des prévisions, `model/registry.py` conserve toutes les versions
  précédentes — mettre à jour `registry.json` pour repointer `production`
  vers la version antérieure, puis redémarrer `api_predict`.
- Dégradation contrôlée : les 3 API sont conçues pour échouer proprement
  (503 explicite si pas de modèle en production / LLM non configuré,
  message clair si une donnée est indisponible) plutôt que de renvoyer une
  réponse invalide — vérifier que c'est bien le comportement observé avant
  d'intervenir plus lourdement.

### 1.4 Communication

Pour un commanditaire réel (ARS / groupement hospitalier), documenter au
minimum : service(s) affecté(s), heure de détection, impact utilisateur
(ex : prévisions indisponibles vs. dashboard entièrement inaccessible),
heure de résolution.

### 1.5 Post-mortem

Ajouter une entrée à `INCIDENTS.md` selon le gabarit **Détection →
Diagnostic → Correctif → Prévention**, même si l'incident semble mineur —
c'est ce journal qui a permis de détecter et corriger 9 bugs réels pendant
le développement (voir `INCIDENTS.md`).

## 2. Exemple concret (incident réel)

Worked example basé sur l'incident du 2026-08-08 documenté dans
`INCIDENTS.md` ("Événement de démarrage FastAPI casse 7 tests api_data"),
reformulé ici du point de vue d'une exploitation en production plutôt que
du développement.

**Scénario** : `api_data` ne démarre pas (ou redémarre en boucle) après un
déploiement.

1. **Détection** — `ServiceIndisponible` se déclenche dans Prometheus pour
   `job="episcope-api-data"` ; `docker compose ps` montre le conteneur en
   état `Restarting`.
2. **Diagnostic** — `docker compose logs api_data` : la pile d'erreur montre
   `sqlalchemy.exc.OperationalError: connection to server ... Connection
   refused`. Le nœud `lifespan` d'`api_data` (`backend/api_data/main.py`)
   appelle `init_postgres_schema()` au démarrage : si PostgreSQL n'est pas
   encore prêt (ou down), le démarrage échoue.
3. **Mitigation** — vérifier `docker compose ps postgres` : si le
   conteneur PostgreSQL est down, le redémarrer d'abord
   (`docker compose up -d postgres`), attendre son healthcheck
   (`pg_isready`), puis `docker compose restart api_data`. Le
   `depends_on: postgres: condition: service_healthy` de
   `docker-compose.yml` doit normalement empêcher ce cas au premier
   démarrage — un redémarrage manuel de `postgres` seul (hors `docker
   compose up` complet) peut le recréer.
4. **Correctif structurel déjà en place** : `init_postgres_schema()` est
   idempotente (crée les tables si absentes, ne fait rien sinon) — aucune
   action corrective sur le schéma n'est nécessaire, seulement remettre
   PostgreSQL disponible.
5. **Prévention** : le `healthcheck` PostgreSQL + `depends_on: condition:
   service_healthy` (`docker-compose.yml`) sont la prévention structurelle
   de ce cas. Si l'incident se reproduit malgré cela, envisager un
   `restart: on-failure` avec backoff plus long, ou un healthcheck
   `api_data` avec `start_period` augmenté.

## 3. Compétences couvertes

C21. Ce runbook complète le journal d'incidents réels (`INCIDENTS.md`) par
une procédure réutilisable, et un exemple concret ancré dans un incident
effectivement rencontré pendant ce projet.
