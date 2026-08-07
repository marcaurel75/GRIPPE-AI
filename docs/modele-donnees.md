# Modèle de données — ÉpiScope (C15)

Ce document décrit le modèle de données conceptuel et sa répartition entre
PostgreSQL et DuckDB. Le schéma RGPD détaillé (registre de traitement,
minimisation, non-réidentification) sera formalisé dans `docs/rgpd.md` en
Phase 1 (C4) ; les principes structurants qui en découlent sont posés ici
puisqu'ils conditionnent le modèle de données.

## 1. Granularité

La maille retenue pour l'ensemble des indicateurs est **hebdomadaire ×
région** (13 régions métropolitaines + DROM selon disponibilité des sources) :

- c'est la maille native de publication du Réseau Sentinelles (incidence
  hebdomadaire par grande région) ;
- c'est une maille **structurellement non ré-identifiante** : aucun
  agrégat individuel, pas de commune, pas de patient. C'est le principe de
  minimisation RGPD appliqué dès la conception du schéma, avant même la
  question du stockage.

## 2. Pourquoi deux moteurs de stockage

| Moteur | Rôle | Contenu |
|---|---|---|
| **PostgreSQL** | Référentiel + données servies par l'API | Tables normalisées : régions, semaines épidémiologiques, agrégats hebdo/région (incidence, urgences, météo, calendrier), prévisions produites par le modèle |
| **DuckDB** | Couche analytique « big data » | Mêmes séries mais à la granularité brute d'ingestion (avant agrégation), sur tout l'historique disponible, pour le requêtage OLAP et le feature engineering (Phase 2) |

Le pipeline d'ingestion (Phase 1) écrit dans les deux : DuckDB reçoit les
données quasi brutes (une ligne par source par date de publication), pendant
que PostgreSQL reçoit la version agrégée hebdo/région qui alimente l'API
`/data`. Cette séparation évite de faire porter à PostgreSQL des scans
analytiques lourds sur plusieurs années de séries, et évite de faire de
DuckDB le moteur transactionnel d'une API (usage pour lequel il n'est pas
conçu).

## 3. Modèle conceptuel (entités)

```mermaid
erDiagram
    REGION ||--o{ INDICATEUR_HEBDO : concerne
    SEMAINE_EPIDEMIO ||--o{ INDICATEUR_HEBDO : concerne
    REGION ||--o{ PREVISION : concerne
    SEMAINE_EPIDEMIO ||--o{ PREVISION : concerne
    REGION ||--o{ CALENDRIER_SCOLAIRE : appartient_a_zone

    REGION {
        int id PK
        string code_insee
        string nom
        string zone_scolaire
    }

    SEMAINE_EPIDEMIO {
        int id PK
        int annee
        int numero_semaine_iso
        date date_debut
        date date_fin
    }

    INDICATEUR_HEBDO {
        int id PK
        int region_id FK
        int semaine_id FK
        float incidence_grippe_sentinelles
        float incidence_ira_sentinelles
        float incidence_gastro_sentinelles
        float volume_passages_urgences_oscour
        float volume_actes_sos_medecins
        float temperature_moyenne
        float humidite_moyenne
        bool periode_vacances_scolaires
        string source_maj
        timestamp ingere_le
    }

    PREVISION {
        int id PK
        int region_id FK
        int semaine_id FK
        float incidence_grippe_prevue
        float intervalle_confiance_bas
        float intervalle_confiance_haut
        string version_modele
        timestamp predit_le
    }

    CALENDRIER_SCOLAIRE {
        int id PK
        string zone_scolaire
        date date_debut_vacances
        date date_fin_vacances
        string libelle_periode
    }
```

## 4. Notes de conception

- `INDICATEUR_HEBDO` est la table pivot agrégée (incidence × météo ×
  calendrier, C3) servie par `GET /data`.
- `PREVISION` est alimentée par la Brique 1 (modèle) via le pipeline
  d'entraînement/inférence, et lue par `GET /predict` — jamais écrite par
  l'agent conversationnel (Brique 2), qui ne fait que la consommer.
- `version_modele` sur `PREVISION` permet la traçabilité entre une prévision
  et la version du modèle (registry, C13) qui l'a produite — nécessaire pour
  le monitoring de non-régression (C11, C12).
- Aucune table ne contient d'identifiant individuel, d'adresse précise ou de
  donnée de santé nominative : conforme à la contrainte « aucune donnée
  patient » du projet.
- Le détail des contraintes (clés étrangères, index, unicité
  région+semaine) sera formalisé en DDL PostgreSQL lors de la Phase 1 (C4),
  avec la documentation RGPD complète.

## 5. Compétences couvertes

C15 (modèle de données, volet cadre technique). Prépare directement C2, C3,
C4 (Phase 1) et C9, C11, C12, C13 (Phase 2).
