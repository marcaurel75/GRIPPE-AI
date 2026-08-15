"""C1 — une source d'ingestion qui échoue (réseau indisponible, timeout,
erreur de format) ne doit jamais lever d'exception non gérée : elle doit
retourner un IngestionResult en échec, pour que l'orchestrateur (run_all.py)
puisse enchaîner sur les sources suivantes."""
from __future__ import annotations

import requests

from data_pipeline import config, database as db
from data_pipeline.ingestion import base, calendrier_scolaire, meteo_france, sentinelles, urgences_spf


def _casser_le_reseau(monkeypatch):
    # Remplace requests.get par une fonction qui simule systématiquement
    # une panne réseau, pour tester la tolérance aux pannes de chaque source.
    def _leve(*args, **kwargs):
        raise requests.exceptions.ConnectionError("réseau indisponible (simulé pour le test)")

    monkeypatch.setattr(base.requests, "get", _leve)


def test_sentinelles_tolere_une_panne_reseau(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    db.init_duckdb_schema()
    _casser_le_reseau(monkeypatch)

    resultat = sentinelles.ingest()

    # Échec propre (pas d'exception qui remonte), avec zéro ligne ingérée.
    assert resultat.succes is False
    assert resultat.lignes_ingerees == 0


def test_urgences_spf_tolere_une_panne_reseau(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    db.init_duckdb_schema()
    _casser_le_reseau(monkeypatch)

    resultat = urgences_spf.ingest()

    assert resultat.succes is False
    assert resultat.lignes_ingerees == 0


def test_meteo_france_tolere_une_panne_reseau(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    db.init_duckdb_schema()
    _casser_le_reseau(monkeypatch)

    resultat = meteo_france.ingest(periodes=["latest-2025-2026"])

    assert resultat.succes is False
    # Vérifie en plus qu'un message d'erreur explicite est bien renseigné
    # (utile en observabilité, pas seulement "ça a échoué").
    assert resultat.erreur is not None


def test_calendrier_scolaire_tolere_une_panne_reseau(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    db.init_duckdb_schema()
    _casser_le_reseau(monkeypatch)

    resultat = calendrier_scolaire.ingest()

    assert resultat.succes is False
    assert resultat.erreur is not None


def test_orchestrateur_continue_apres_echec_dune_source(tmp_path, monkeypatch):
    """Une source qui lève une exception au lieu de la capturer (bug potentiel)
    ne doit pas non plus interrompre l'exécution des autres — filet de sécurité
    de run_all() en plus de la tolérance interne à chaque script."""
    monkeypatch.setattr(config, "DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    # SQLite en mémoire à la place de PostgreSQL : évite d'avoir besoin
    # d'une vraie base pour ce test, qui ne porte que sur l'orchestration.
    monkeypatch.setattr(config, "POSTGRES_URL", "sqlite:///:memory:", raising=False)

    from data_pipeline.ingestion import run_all as run_all_module

    def source_cassee():
        # Simule une source qui laisse échapper une exception au lieu de la
        # capturer proprement (contrairement aux vraies sources testées ci-dessus).
        raise RuntimeError("échec non intercepté (simulé)")

    def source_ok():
        return base.IngestionResult(source="ok", succes=True, lignes_ingerees=1)

    # Remplace l'initialisation des schémas (pas testée ici) et la liste
    # réelle des sources par ce scénario contrôlé : une source cassée, une OK.
    monkeypatch.setattr(run_all_module, "init_duckdb_schema", lambda: None)
    monkeypatch.setattr(run_all_module, "init_postgres_schema", lambda: None)
    monkeypatch.setattr(run_all_module, "SOURCES", [("cassee", source_cassee), ("ok", source_ok)])

    resultats = run_all_module.run_all()

    # Les deux sources ont bien produit un résultat (la 2e n'a pas été
    # empêchée de s'exécuter par l'échec de la 1re).
    assert len(resultats) == 2
    assert resultats[0].succes is False
    assert resultats[1].succes is True
