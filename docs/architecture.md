# Architecture technique — ÉpiScope (C15)

Ce document décrit le cadre technique du projet : vue d'ensemble, flux de
données, choix technologiques justifiés, et séparation stricte des deux
briques IA. Il s'appuie sur le besoin exprimé dans le cahier des charges (C14,
à intégrer dans `docs/cahier-des-charges.md`).

## 1. Vue d'ensemble

ÉpiScope est composé de cinq grands ensembles, déployés en local via Docker
Compose :

1. **Ingestion** — scripts Python qui collectent les données publiques
   (Sentinelles, Santé Publique France / Géodes, Météo-France, calendrier
   scolaire) et les chargent dans le stockage.
2. **Stockage** — PostgreSQL (référentiel + données agrégées servies par les
   API) et DuckDB (séries longues, requêtage analytique).
3. **Modèle prédictif** — pipeline d'entraînement XGBoost, exposé via
   `POST /predict`.
4. **Agent IA** — orchestration LangGraph d'un LLM préexistant, avec RAG sur
   les fiches de prévention, exposé via l'API applicative et consommé par le
   frontend (chat).
5. **Application** — API FastAPI (`/data`, `/predict`), frontend React/TS,
   supervision Prometheus/Grafana/Evidently.

```mermaid
flowchart LR
    subgraph Sources["Sources publiques"]
        S1[Réseau Sentinelles]
        S2["Santé Publique France<br/>Géodes OSCOUR / SOS Médecins"]
        S3[Météo-France]
        S4[Calendrier scolaire]
        S5["Fiches prévention<br/>SPF / Ameli"]
    end

    subgraph Ingestion["data_pipeline/ingestion (C1)"]
        ING[Scripts d'extraction<br/>tolérants aux pannes]
    end

    subgraph Stockage["Stockage (C2, C3, C4)"]
        PG[(PostgreSQL 16<br/>référentiel + agrégats hebdo/région)]
        DDB[(DuckDB<br/>séries longues, requêtage OLAP)]
        VEC[(Index RAG<br/>fiches prévention)]
    end

    subgraph ModeleIA["Brique 1 — Modèle NOUS (C9, C11, C12, C13)"]
        FE[Feature engineering<br/>météo + calendrier + dynamique récente]
        XGB[XGBoost<br/>split temporel strict]
        REG[(Registry de modèles)]
    end

    subgraph AgentIA["Brique 2 — Agent LLM préexistant (C7, C8, C10)"]
        LG["LangGraph — agent à appel d'outils natif<br/>chatbot (LLM + tool-calling) ↔ tools<br/>(get_incidence, get_forecast, search_advice)"]
    end

    subgraph API["Backend FastAPI"]
        APID["/data (C5)"]
        APIP["/predict (C9)"]
        APIA["/agent (C10)"]
    end

    subgraph Front["Frontend React/TS (C17)"]
        DASH[Dashboard : carte, courbes, prévision, chat]
    end

    subgraph Supervision["Monitoring (C11, C20)"]
        PROM[Prometheus]
        GRAF[Grafana]
        EVID[Evidently<br/>drift + RMSE/MAPE]
    end

    S1 & S2 & S3 & S4 --> ING
    S5 --> VEC
    ING --> PG
    ING --> DDB
    DDB --> FE --> XGB --> REG --> APIP
    PG --> APID
    APID --> LG
    APIP --> LG
    VEC --> LG
    LG --> APIA
    APID --> DASH
    APIP --> DASH
    APIA --> DASH
    API --> PROM --> GRAF
    XGB -.-> EVID -.-> GRAF
```

## 2. Séparation stricte des deux briques IA

Le projet comporte **deux composants IA distincts, qui ne doivent jamais être
confondus** :

| | Brique 1 — Modèle prédictif | Brique 2 — Agent conversationnel |
|---|---|---|
| Nature | Modèle de série temporelle **entraîné par nous** | LLM **préexistant**, orchestré |
| Technique | XGBoost, features météo + calendrier scolaire + dynamique récente | LangChain + LangGraph, agent à états, RAG |
| Split des données | **Strictement temporel** (jamais aléatoire) — évite toute fuite du futur vers le passé | Sans objet (pas d'entraînement) |
| Exposition | `POST /predict` | Nœuds d'agent appelant `/data`, `/predict`, et une recherche RAG |
| Compétences couvertes | C9, C11, C12, C13 | C7, C8, C10 |

L'agent ne fait **jamais** de prévision lui-même : il appelle l'API `/predict`
comme un outil (`get_forecast`) et reformule/explique le résultat renvoyé par
la Brique 1. Cette frontière est un garde-fou anti-hallucination : le LLM ne
doit produire aucun chiffre qu'il n'a pas obtenu via `get_incidence`,
`get_forecast` ou `search_advice`.

## 3. Justification des choix technologiques

- **PostgreSQL 16** : moteur transactionnel pour le référentiel (régions,
  semaines épidémiologiques) et les agrégats servis par l'API `/data` —
  volumétrie modeste, besoin de requêtes relationnelles simples, pagination
  et jointures pour l'API.
- **DuckDB** : moteur analytique embarqué (fichier local, zéro serveur
  supplémentaire) pour les requêtes OLAP sur séries longues (plusieurs années
  de données hebdomadaires multi-régions) — évite de solliciter PostgreSQL
  pour des scans analytiques lourds, et sert de couche « big data » légère
  adaptée à un déploiement local, conformément à la contrainte de stack.
- **FastAPI** : typage Python natif (Pydantic), génération automatique
  d'OpenAPI, cohérent avec l'écosystème data science (pandas, XGBoost) déjà
  utilisé côté modèle.
- **React + TypeScript** : typage statique côté frontend, écosystème mature
  pour cartes régionales et graphiques de séries temporelles.
- **Docker Compose (local)** : la contrainte de stack impose un déploiement
  local — pas d'orchestrateur cloud. Chaque service (Postgres, API, frontend,
  Prometheus, Grafana) est un conteneur démarré via `docker compose up`.
- **Deux pipelines GitHub Actions séparés** : le cycle de vie du modèle
  (entraînement, évaluation, registry) a une cadence et des déclencheurs
  différents du cycle de vie applicatif (lint, tests, build, déploiement
  local) — les mélanger rendrait les deux pipelines plus lents et plus
  fragiles, et brouillerait la preuve de C13 vs C19.
- **Prometheus/Grafana + Evidently** : Prometheus/Grafana couvrent la
  supervision applicative générique (C20 — latence API, erreurs,
  healthchecks) ; Evidently est spécialisé dans le monitoring de modèles ML
  (dérive de données, dérive de performance) et couvre C11 spécifiquement.

## 4. Authentification de l'API `/data`

L'API `/data` (C5) est authentifiée par clé API statique transmise en en-tête
(`X-API-Key`), vérifiée côté FastAPI contre `API_SECRET_KEY` (voir
`.env.example`). Ce mécanisme est volontairement simple (projet de
certification, déploiement local, pas d'exposition publique) ; un mécanisme
plus robuste (OAuth2/JWT) serait requis pour une mise en production réelle —
ce compromis est documenté ici pour justifier le choix.

## 5. Environnements

Un seul environnement cible : **local**, via `docker compose up`. Pas
d'environnement de production distant (hors périmètre de la contrainte de
stack). Les pipelines CI/CD (C13, C19) valident et construisent les artefacts
(modèle versionné, images Docker) mais le déploiement final reste local,
conformément à la consigne.

## 6. Compétences couvertes par ce document

C15 (cadre technique). Sert également de support à C16 (coordination du
développement, en tant que référence partagée) et sera complété phase par
phase (schémas d'API en Phase 1/2, composants frontend en Phase 4).
