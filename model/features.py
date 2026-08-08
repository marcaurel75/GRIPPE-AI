"""Feature engineering (Phase 2) : construit la table d'apprentissage à
partir de l'agrégat hebdo x régional (C3), pour prévoir l'incidence grippe
à S+1 par région.

Point de vigilance anti-fuite (data leakage) : au moment de la prévision
(nous sommes en semaine S, on veut prévoir S+1), on ne connaît PAS encore
la météo ni l'incidence de S+1 — seules les valeurs de S et avant sont
utilisables comme features de dynamique récente / météo. En revanche, le
calendrier scolaire de S+1 EST déjà connu à l'avance (calendrier publié
plusieurs mois avant) : `part_academies_en_vacances` de la semaine CIBLE
peut donc légitimement être une feature, contrairement à l'incidence ou la
météo de cette même semaine.
"""
from __future__ import annotations

import datetime as dt

import pandas as pd

from data_pipeline.aggregation.weekly_regional import build_indicateur_hebdo

CIBLE = "incidence_grippe_S_plus_1"

COLONNES_FEATURES = [
    "incidence_grippe_S",
    "incidence_grippe_S_moins_1",
    "incidence_grippe_S_moins_2",
    "incidence_grippe_S_moins_3",
    "incidence_grippe_moyenne_mobile_4",
    "incidence_ira_S",
    "incidence_gastro_S",
    "temperature_moyenne_S",
    "humidite_moyenne_S",
    "part_academies_en_vacances_S_plus_1",
    "numero_semaine_iso_S_plus_1",
]

COLONNES_CLE = ["region_code_insee", "annee", "numero_semaine_iso"]


def build_feature_table(indicateur_hebdo: pd.DataFrame | None = None) -> pd.DataFrame:
    """Une ligne par (région, semaine S) avec la cible S+1 et les features
    dérivées. Contient des NaN (semaines sans historique suffisant, ou en
    fin de série sans semaine suivante) — voir `table_apprentissage_complete`
    pour la version filtrée utilisée à l'entraînement."""
    df = indicateur_hebdo if indicateur_hebdo is not None else build_indicateur_hebdo()
    if df.empty:
        return pd.DataFrame(columns=[*COLONNES_CLE, CIBLE, *COLONNES_FEATURES])

    df = df.sort_values([*COLONNES_CLE]).reset_index(drop=True)

    groupes = []
    for _, g in df.groupby("region_code_insee", sort=False):
        g = g.reset_index(drop=True).copy()
        g["incidence_grippe_S"] = g["incidence_grippe_sentinelles"]
        g["incidence_grippe_S_moins_1"] = g["incidence_grippe_sentinelles"].shift(1)
        g["incidence_grippe_S_moins_2"] = g["incidence_grippe_sentinelles"].shift(2)
        g["incidence_grippe_S_moins_3"] = g["incidence_grippe_sentinelles"].shift(3)
        g["incidence_grippe_moyenne_mobile_4"] = g["incidence_grippe_sentinelles"].rolling(4).mean()
        g["incidence_ira_S"] = g["incidence_ira_sentinelles"]
        g["incidence_gastro_S"] = g["incidence_gastro_sentinelles"]
        g["temperature_moyenne_S"] = g["temperature_moyenne"]
        g["humidite_moyenne_S"] = g["humidite_moyenne"]

        g[CIBLE] = g["incidence_grippe_sentinelles"].shift(-1)
        g["part_academies_en_vacances_S_plus_1"] = g["part_academies_en_vacances"].shift(-1)
        g["numero_semaine_iso_S_plus_1"] = g["numero_semaine_iso"].shift(-1)

        groupes.append(g[[*COLONNES_CLE, CIBLE, *COLONNES_FEATURES]])

    return pd.concat(groupes, ignore_index=True)


def table_apprentissage_complete(indicateur_hebdo: pd.DataFrame | None = None) -> pd.DataFrame:
    """Table sans valeur manquante sur la cible ni les features — c'est celle
    utilisée pour l'entraînement (voir model/tests/test_data_quality.py)."""
    table = build_feature_table(indicateur_hebdo)
    table = table.dropna(subset=[CIBLE, *COLONNES_FEATURES]).reset_index(drop=True)
    if not table.empty:
        table["numero_semaine_iso_S_plus_1"] = table["numero_semaine_iso_S_plus_1"].astype(int)
    return table


def semaine_suivante(annee: int, numero_semaine_iso: int) -> tuple[int, int]:
    debut = dt.date.fromisocalendar(annee, numero_semaine_iso, 1)
    suivante = debut + dt.timedelta(weeks=1)
    iso = suivante.isocalendar()
    return iso.year, iso.week


def construire_vecteur_inference(historique_region: pd.DataFrame, part_academies_en_vacances_cible: float | None) -> pd.Series:
    """À partir de l'historique récent (>= 4 semaines, ordre chronologique
    croissant) d'UNE région, construit le vecteur de features pour prévoir
    la semaine suivant la dernière semaine disponible (utilisé par
    backend/api_predict, C9).

    `part_academies_en_vacances_cible` doit être fourni séparément (calendrier
    de la semaine cible, connu à l'avance — voir
    data_pipeline.aggregation.weekly_regional.calendrier_part_academies_en_vacances),
    car `indicateur_hebdo` ne contient pas encore de ligne pour une semaine
    future : c'est la seule feature de ce vecteur qui n'est pas dérivée
    directement de l'historique.
    """
    if len(historique_region) < 4:
        raise ValueError(f"Historique insuffisant pour construire les features (4 semaines minimum, {len(historique_region)} fournie(s)).")

    table = build_feature_table(historique_region)
    derniere = table.iloc[-1].copy()
    annee_cible, semaine_cible = semaine_suivante(int(derniere["annee"]), int(derniere["numero_semaine_iso"]))
    derniere["numero_semaine_iso_S_plus_1"] = semaine_cible
    derniere["part_academies_en_vacances_S_plus_1"] = part_academies_en_vacances_cible
    derniere["annee_cible"] = annee_cible
    derniere["numero_semaine_iso_cible"] = semaine_cible
    return derniere
