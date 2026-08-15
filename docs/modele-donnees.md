# Modèle de données — ÉpiScope (C15)

Ce document décrit le modèle de données conceptuel et sa répartition entre
PostgreSQL et DuckDB. Le schéma RGPD détaillé (registre de traitement,
minimisation, non-réidentification) est formalisé dans
[docs/rgpd.md](rgpd.md) (C4).

> **Mise à jour Phase 1.** Le schéma ci-dessous a été affiné lors de
> l'implémentation (`data_pipeline/database.py`) par rapport à la version
> Phase 0 : voir §3bis pour le détail et la justification de chaque
> ajustement. La version SQLAlchemy fait foi.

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
        float taux_passages_urgences_grippe
        float taux_actes_sos_medecins_grippe
        float taux_passages_urgences_ira
        float taux_actes_sos_medecins_ira
        float taux_passages_urgences_gastro
        float taux_actes_sos_medecins_gastro
        float temperature_moyenne
        float humidite_moyenne
        float part_academies_en_vacances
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
```

## 3bis. Ajustements faits lors de l'implémentation (Phase 1)

| Point Phase 0 | Ajustement Phase 1 | Pourquoi |
|---|---|---|
| `REGION.zone_scolaire` (1 zone par région) | Supprimé. Remplacé par `INDICATEUR_HEBDO.part_academies_en_vacances` (proportion 0–1) | Les zones A/B/C sont définies par **académie**, pas par région, et une région peut contenir plusieurs académies (ex. Nouvelle-Aquitaine = Bordeaux + Limoges + Poitiers, pas toujours dans la même zone). Un champ unique par région aurait fabriqué une fausse précision. Le détail par académie (table `CALENDRIER_SCOLAIRE` conceptuelle) est conservé dans DuckDB (`raw_calendrier_scolaire`) et agrégé en proportion lors du calcul de `INDICATEUR_HEBDO` (C3). |
| `INDICATEUR_HEBDO.volume_passages_urgences_oscour` / `volume_actes_sos_medecins` (1 champ chacun) | Éclatés en 6 champs `taux_{passages_urgences,actes_sos_medecins}_{grippe,ira,gastro}` | La source réelle (SPF ODISSÉ, ex-Géodes) publie un jeu de données **par pathologie**, en taux pour 10 000 passages/actes — pas un volume brut agrégé toutes causes. Conserver la même décomposition que Sentinelles (grippe/IRA/gastro) permet de croiser les deux sources pathologie par pathologie. |
| `INDICATEUR_HEBDO.source_maj` | Supprimé (redondant avec `ingere_le` + traçabilité au niveau DuckDB) | Simplification : la table `raw_*` DuckDB associée à chaque source fait déjà foi pour la traçabilité amont. |
| Table `CALENDRIER_SCOLAIRE` dédiée en PostgreSQL | Non créée en PostgreSQL (reste en DuckDB uniquement, `raw_calendrier_scolaire`, au grain académie) | L'API `/data` sert `INDICATEUR_HEBDO` (qui contient déjà `part_academies_en_vacances`) ; dupliquer le calendrier brut en PostgreSQL n'aurait servi aucun usage identifié en Phase 1. |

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
- Les contraintes (clés étrangères, unicité région+semaine, unicité
  code_insee) sont implémentées dans `data_pipeline/database.py` (SQLAlchemy)
  et détaillées dans `docs/rgpd.md` pour le volet RGPD.

## 5. Compétences couvertes

C15 (modèle de données, volet cadre technique). Prépare directement C2, C3,
C4 (Phase 1) et C9, C11, C12, C13 (Phase 2).
