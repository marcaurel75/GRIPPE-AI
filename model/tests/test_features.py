"""C12 — feature engineering : anti-fuite (data leakage) et cohérence des lags."""
from __future__ import annotations

import pandas as pd

from model.model import CIBLE, COLONNES_FEATURES, build_feature_table, table_apprentissage_complete


def _indicateur_hebdo_synthetique() -> pd.DataFrame:
    """4 semaines consécutives, 1 région, valeurs connues à la main pour
    vérifier les décalages (lags) sans ambiguïté."""
    return pd.DataFrame(
        {
            "region_code_insee": ["75"] * 4,
            "annee": [2024] * 4,
            "numero_semaine_iso": [1, 2, 3, 4],
            "incidence_grippe_sentinelles": [10.0, 20.0, 30.0, 40.0],
            "incidence_ira_sentinelles": [1.0, 2.0, 3.0, 4.0],
            "incidence_gastro_sentinelles": [5.0, 5.0, 5.0, 5.0],
            "temperature_moyenne": [1.0, 2.0, 3.0, 4.0],
            "humidite_moyenne": [80.0, 81.0, 82.0, 83.0],
            "part_academies_en_vacances": [0.0, 1.0, 0.0, 1.0],
        }
    )


def test_cible_nest_jamais_une_feature():
    """Garde-fou anti-fuite structurel : la cible ne doit jamais apparaître
    dans la liste des features utilisées pour l'entraînement."""
    assert CIBLE not in COLONNES_FEATURES


def test_la_cible_est_bien_la_semaine_suivante():
    table = build_feature_table(_indicateur_hebdo_synthetique())
    ligne_semaine_1 = table[table.numero_semaine_iso == 1].iloc[0]
    # cible de la semaine 1 = incidence observée en semaine 2
    assert ligne_semaine_1[CIBLE] == 20.0


def test_les_lags_ne_regardent_jamais_vers_le_futur():
    table = build_feature_table(_indicateur_hebdo_synthetique())
    ligne_semaine_3 = table[table.numero_semaine_iso == 3].iloc[0]
    # Vérifie que S, S-1, S-2 pointent bien vers le passé (semaines 3, 2, 1),
    # jamais vers une valeur postérieure à la semaine 3.
    assert ligne_semaine_3["incidence_grippe_S"] == 30.0
    assert ligne_semaine_3["incidence_grippe_S_moins_1"] == 20.0
    assert ligne_semaine_3["incidence_grippe_S_moins_2"] == 10.0


def test_calendrier_de_la_semaine_cible_est_autorise():
    """Contrairement à la météo/l'incidence, le calendrier scolaire de S+1
    est connu à l'avance : ce n'est PAS une fuite de le fournir en feature."""
    table = build_feature_table(_indicateur_hebdo_synthetique())
    ligne_semaine_1 = table[table.numero_semaine_iso == 1].iloc[0]
    # semaine 2 était en vacances (part=1.0) dans les données synthétiques
    assert ligne_semaine_1["part_academies_en_vacances_S_plus_1"] == 1.0


def test_table_complete_sans_valeur_manquante():
    table = table_apprentissage_complete(_indicateur_hebdo_synthetique())
    # Après filtrage, ni la cible ni aucune feature ne doit contenir de NaN.
    assert not table[[CIBLE, *COLONNES_FEATURES]].isna().any().any()
