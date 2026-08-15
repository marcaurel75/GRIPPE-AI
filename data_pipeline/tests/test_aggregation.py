"""C3 — agrégation temporelle hebdomadaire x géographique régionale.

Utilise des données synthétiques (pas les vraies séries) pour tester la
logique de combinaison indépendamment du réseau : mise au même grain
(région x semaine ISO) des quatre sources, et calcul de la proportion
d'académies en vacances.
"""
from __future__ import annotations

import datetime as dt

import pytest
from sqlalchemy import text

from data_pipeline import config, database as db
from data_pipeline.aggregation import weekly_regional


@pytest.fixture()
def duckdb_test(tmp_path, monkeypatch):
    # Redirige DUCKDB_PATH vers un fichier temporaire isolé (un par test),
    # pour ne jamais toucher au vrai fichier de données local.
    monkeypatch.setattr(config, "DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    db.init_duckdb_schema()
    # Renvoie la fonction (pas encore appelée) : le test l'utilisera comme
    # `with duckdb_test() as con:`.
    return db.duckdb_connection


def test_semaine_bounds_iso():
    # La semaine ISO 1 de 2024 commence le lundi 2024-01-01.
    debut, fin = weekly_regional._semaine_bounds(2024, 1)
    assert debut == dt.date(2024, 1, 1)
    assert fin == dt.date(2024, 1, 7)


def test_build_indicateur_hebdo_combine_les_quatre_sources(duckdb_test):
    now = dt.datetime.now(dt.timezone.utc)
    # Insère une ligne synthétique dans chacune des 4 tables brutes, toutes
    # pour la même (région, semaine) — vérifie que build_indicateur_hebdo()
    # les combine bien en une seule ligne agrégée.
    with duckdb_test() as con:
        con.execute(
            text(
                "INSERT INTO raw_sentinelles ("
                "indicateur_code, indicateur_libelle, semaine, region_code_insee, region_nom, "
                "incidence, incidence_bas, incidence_haut, incidence_100k, incidence_100k_bas, incidence_100k_haut, ingere_le"
                ") VALUES (3, 'grippe', 202401, '75', 'NOUVELLE-AQUITAINE', 100, 0, 200, 10.0, 0, 20, :now)"
            ),
            {"now": now},
        )
        con.execute(
            text(
                "INSERT INTO raw_urgences_spf ("
                "pathologie, semaine, date_complet, region_code_insee, region_nom, tranche_age, "
                "taux_passages_urgences, taux_hospit_urgences, taux_actes_sos_medecins, ingere_le"
                ") VALUES ('grippe', '2024-S01', '2024-01-02', '75', 'Nouvelle-Aquitaine', 'Tous âges', 5.0, 1.0, 3.0, :now)"
            ),
            {"now": now},
        )
        # Deux relevés météo la même semaine (1er et 3 janvier) : sert à
        # vérifier que la moyenne hebdomadaire est bien calculée (5.0 et 7.0 -> 6.0).
        con.execute(
            text(
                "INSERT INTO raw_meteo (departement_code, region_code_insee, num_poste, date, temperature_moyenne, humidite_moyenne, ingere_le) "
                "VALUES ('33', '75', '07510', '2024-01-01', 5.0, 80.0, :now)"
            ),
            {"now": now},
        )
        con.execute(
            text(
                "INSERT INTO raw_meteo (departement_code, region_code_insee, num_poste, date, temperature_moyenne, humidite_moyenne, ingere_le) "
                "VALUES ('33', '75', '07510', '2024-01-03', 7.0, 90.0, :now)"
            ),
            {"now": now},
        )
        # Seule l'académie de Bordeaux (sur les 3 académies de Nouvelle-Aquitaine :
        # Bordeaux, Limoges, Poitiers) est en vacances sur la semaine testée.
        con.execute(
            text(
                "INSERT INTO raw_calendrier_scolaire (academie, region_code_insee, zone, annee_scolaire, description, date_debut, date_fin, ingere_le) "
                "VALUES ('Bordeaux', '75', 'Zone A', '2023-2024', 'Vacances de Noël', '2023-12-23', '2024-01-07', :now)"
            ),
            {"now": now},
        )
        con.commit()

    resultat = weekly_regional.build_indicateur_hebdo()
    # Isole la ligne agrégée correspondant à la région/semaine testée.
    ligne = resultat[(resultat.region_code_insee == "75") & (resultat.annee == 2024) & (resultat.numero_semaine_iso == 1)]
    assert len(ligne) == 1
    ligne = ligne.iloc[0]

    # Vérifie que chaque source a bien été reportée/calculée correctement
    # dans la ligne agrégée finale.
    assert ligne["incidence_grippe_sentinelles"] == pytest.approx(10.0)
    assert ligne["taux_passages_urgences_grippe"] == pytest.approx(5.0)
    assert ligne["taux_actes_sos_medecins_grippe"] == pytest.approx(3.0)
    assert ligne["temperature_moyenne"] == pytest.approx(6.0)
    assert ligne["humidite_moyenne"] == pytest.approx(85.0)
    # 1 académie en vacances sur 3 dans la région -> proportion 1/3.
    assert ligne["part_academies_en_vacances"] == pytest.approx(1 / 3)


def test_build_indicateur_hebdo_vide_si_aucune_donnee(duckdb_test):
    with duckdb_test():
        pass  # tables déjà créées vides par le fixture, ne rien insérer
    resultat = weekly_regional.build_indicateur_hebdo()
    # Aucune donnée brute -> l'agrégat doit être vide, pas une erreur.
    assert resultat.empty
