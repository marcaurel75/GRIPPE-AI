"""C3 — agrégation temporelle hebdomadaire x géographique régionale.

Utilise des données synthétiques (pas les vraies séries) pour tester la
logique de combinaison indépendamment du réseau : mise au même grain
(région x semaine ISO) des quatre sources, et calcul de la proportion
d'académies en vacances.
"""
from __future__ import annotations

import datetime as dt

import pytest

from data_pipeline import config, db
from data_pipeline.aggregation import weekly_regional


@pytest.fixture()
def duckdb_test(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    db.init_duckdb_schema()
    return db.get_duckdb_connection


def test_semaine_bounds_iso():
    # La semaine ISO 1 de 2024 commence le lundi 2024-01-01.
    debut, fin = weekly_regional._semaine_bounds(2024, 1)
    assert debut == dt.date(2024, 1, 1)
    assert fin == dt.date(2024, 1, 7)


def test_build_indicateur_hebdo_combine_les_quatre_sources(duckdb_test):
    con = duckdb_test()
    now = dt.datetime.now(dt.timezone.utc)
    try:
        con.execute(
            "INSERT INTO raw_sentinelles VALUES "
            "(3, 'grippe', 202401, '75', 'NOUVELLE-AQUITAINE', 100, 0, 200, 10.0, 0, 20, ?)",
            [now],
        )
        con.execute(
            "INSERT INTO raw_urgences_spf VALUES "
            "('grippe', '2024-S01', '2024-01-02', '75', 'Nouvelle-Aquitaine', 'Tous âges', 5.0, 1.0, 3.0, ?)",
            [now],
        )
        con.execute(
            "INSERT INTO raw_meteo VALUES ('33', '75', '07510', '2024-01-01', 5.0, 80.0, ?)",
            [now],
        )
        con.execute(
            "INSERT INTO raw_meteo VALUES ('33', '75', '07510', '2024-01-03', 7.0, 90.0, ?)",
            [now],
        )
        # Seule l'académie de Bordeaux (sur les 3 académies de Nouvelle-Aquitaine :
        # Bordeaux, Limoges, Poitiers) est en vacances sur la semaine testée.
        con.execute(
            "INSERT INTO raw_calendrier_scolaire VALUES "
            "('Bordeaux', '75', 'Zone A', '2023-2024', 'Vacances de Noël', '2023-12-23', '2024-01-07', ?)",
            [now],
        )
    finally:
        con.close()

    resultat = weekly_regional.build_indicateur_hebdo()
    ligne = resultat[(resultat.region_code_insee == "75") & (resultat.annee == 2024) & (resultat.numero_semaine_iso == 1)]
    assert len(ligne) == 1
    ligne = ligne.iloc[0]

    assert ligne["incidence_grippe_sentinelles"] == pytest.approx(10.0)
    assert ligne["taux_passages_urgences_grippe"] == pytest.approx(5.0)
    assert ligne["taux_actes_sos_medecins_grippe"] == pytest.approx(3.0)
    assert ligne["temperature_moyenne"] == pytest.approx(6.0)
    assert ligne["humidite_moyenne"] == pytest.approx(85.0)
    assert ligne["part_academies_en_vacances"] == pytest.approx(1 / 3)


def test_build_indicateur_hebdo_vide_si_aucune_donnee(duckdb_test):
    duckdb_test()  # crée les tables vides, ne rien insérer
    resultat = weekly_regional.build_indicateur_hebdo()
    assert resultat.empty
