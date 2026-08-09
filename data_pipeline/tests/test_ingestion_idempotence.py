"""C1 — régression : relancer une ingestion doit rafraîchir les données, pas
les dupliquer. Bug réel détecté en réexécutant l'ingestion après
l'installation de Docker (raw_sentinelles s'est retrouvée avec exactement
2x le nombre de lignes) — voir INCIDENTS.md."""
from __future__ import annotations

from data_pipeline import config, db
from data_pipeline.ingestion import sentinelles


class _FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_reingestion_sentinelles_ne_duplique_pas_les_lignes(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    db.init_duckdb_schema()

    payload = {
        "data": [
            {"week": 202601, "geo_insee": 11, "geo_name": "ILE-DE-FRANCE", "inc": 10, "inc_low": 0, "inc_up": 20,
             "inc100": 1, "inc100_low": 0, "inc100_up": 2}
        ]
    }
    monkeypatch.setattr(
        "data_pipeline.ingestion.base.requests.get",
        lambda *args, **kwargs: _FakeResponse(payload),
    )

    premier = sentinelles.ingest()
    second = sentinelles.ingest()

    assert premier.succes is True
    assert second.succes is True

    con = db.get_duckdb_connection()
    try:
        total = con.execute("SELECT COUNT(*) FROM raw_sentinelles").fetchone()[0]
    finally:
        con.close()

    # 1 ligne x 3 indicateurs (grippe/ira/gastro) = 3, pas 6, malgré les 2 appels
    assert total == 3
