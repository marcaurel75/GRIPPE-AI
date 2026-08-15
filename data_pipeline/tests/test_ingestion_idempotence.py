"""C1 — régression : relancer une ingestion doit rafraîchir les données, pas
les dupliquer. Bug réel détecté en réexécutant l'ingestion après
l'installation de Docker (raw_sentinelles s'est retrouvée avec exactement
2x le nombre de lignes) — voir INCIDENTS.md."""
from __future__ import annotations

from sqlalchemy import text

from data_pipeline import config, database as db
from data_pipeline.ingestion import sentinelles


class _FakeResponse:
    """Double de test imitant `requests.Response`, pour simuler la réponse
    de l'API Sentiweb sans appel réseau réel."""

    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self):
        # Ne lève jamais : simule toujours une réponse HTTP 200.
        pass

    def json(self):
        return self._payload


def test_reingestion_sentinelles_ne_duplique_pas_les_lignes(tmp_path, monkeypatch):
    # Base DuckDB temporaire et isolée pour ce test.
    monkeypatch.setattr(config, "DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    db.init_duckdb_schema()

    # Un seul enregistrement factice, réutilisé pour les 3 indicateurs
    # (grippe/ira/gastro) puisque `requests.get` est entièrement remplacé.
    payload = {
        "data": [
            {"week": 202601, "geo_insee": 11, "geo_name": "ILE-DE-FRANCE", "inc": 10, "inc_low": 0, "inc_up": 20,
             "inc100": 1, "inc100_low": 0, "inc100_up": 2}
        ]
    }
    # Remplace l'appel HTTP réel par une fonction qui renvoie toujours le
    # même payload factice, quels que soient les arguments.
    monkeypatch.setattr(
        "data_pipeline.ingestion.base.requests.get",
        lambda *args, **kwargs: _FakeResponse(payload),
    )

    # Exécute l'ingestion deux fois de suite — c'est exactement le
    # scénario du bug réel (réexécution après installation de Docker).
    premier = sentinelles.ingest()
    second = sentinelles.ingest()

    assert premier.succes is True
    assert second.succes is True

    with db.duckdb_connection() as con:
        total = con.execute(text("SELECT COUNT(*) FROM raw_sentinelles")).scalar()

    # 1 ligne x 3 indicateurs (grippe/ira/gastro) = 3, pas 6, malgré les 2 appels
    assert total == 3
