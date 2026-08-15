"""C12 — tests de qualité des données en entrée d'entraînement.

Ces tests utilisent des données synthétiques contrôlées plutôt que le
DuckDB de développement (non versionné, non disponible tel quel en CI —
voir .github/workflows/model-ci.yml) : ils vérifient des invariants
structurels qui doivent rester vrais quelle que soit la donnée réelle."""
from __future__ import annotations

import pandas as pd

from model.model import CIBLE, COLONNES_CLE, COLONNES_FEATURES, table_apprentissage_complete


def _indicateur_hebdo_avec_valeurs_limites() -> pd.DataFrame:
    # Jeu de données couvrant volontairement des cas limites : incidence
    # nulle, incidence très forte, humidité à 100%, etc.
    return pd.DataFrame(
        {
            "region_code_insee": ["75"] * 6,
            "annee": [2024] * 6,
            "numero_semaine_iso": [1, 2, 3, 4, 5, 6],
            "incidence_grippe_sentinelles": [0.0, 15.0, 800.0, 12.0, 0.0, 5.0],
            "incidence_ira_sentinelles": [0.0, 10.0, 400.0, 8.0, 0.0, 3.0],
            "incidence_gastro_sentinelles": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
            "temperature_moyenne": [-5.0, 0.0, 10.0, 20.0, 30.0, 15.0],
            "humidite_moyenne": [40.0, 60.0, 80.0, 100.0, 50.0, 70.0],
            "part_academies_en_vacances": [0.0, 1.0, 0.33, 0.0, 1.0, 0.0],
        }
    )


def test_pas_de_doublon_region_semaine_dans_la_table_dapprentissage():
    table = table_apprentissage_complete(_indicateur_hebdo_avec_valeurs_limites())
    # Aucune paire (région, année, semaine) ne doit apparaître deux fois.
    doublons = table.duplicated(subset=COLONNES_CLE).sum()
    assert doublons == 0


def test_part_academies_en_vacances_toujours_dans_lintervalle_0_1():
    table = table_apprentissage_complete(_indicateur_hebdo_avec_valeurs_limites())
    colonne = table["part_academies_en_vacances_S_plus_1"]
    # C'est une proportion : jamais négative, jamais supérieure à 1.
    assert (colonne >= 0).all()
    assert (colonne <= 1).all()


def test_incidence_jamais_negative():
    table = table_apprentissage_complete(_indicateur_hebdo_avec_valeurs_limites())
    for colonne in ["incidence_grippe_S", "incidence_ira_S", "incidence_gastro_S", CIBLE]:
        assert (table[colonne] >= 0).all(), f"valeurs négatives détectées dans {colonne}"


def test_toutes_les_colonnes_features_sont_numeriques():
    table = table_apprentissage_complete(_indicateur_hebdo_avec_valeurs_limites())
    # XGBoost exige des colonnes numériques : une colonne texte/objet
    # passerait inaperçue jusqu'à l'entraînement sinon.
    for colonne in COLONNES_FEATURES:
        assert pd.api.types.is_numeric_dtype(table[colonne]), f"{colonne} n'est pas numérique"


def test_table_vide_geree_sans_erreur():
    # DataFrame avec les bonnes colonnes mais aucune ligne : ne doit pas
    # lever d'exception, juste renvoyer une table vide.
    vide = pd.DataFrame(columns=["region_code_insee", "annee", "numero_semaine_iso", "incidence_grippe_sentinelles", "incidence_ira_sentinelles", "incidence_gastro_sentinelles", "temperature_moyenne", "humidite_moyenne", "part_academies_en_vacances"])
    table = table_apprentissage_complete(vide)
    assert table.empty
