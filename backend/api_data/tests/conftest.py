from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
# StaticPool : garde une seule connexion SQLite en mémoire partagée entre
# tous les usages du moteur (sinon chaque connexion verrait une base vide
# différente, SQLite en mémoire n'étant pas partagé par défaut entre connexions).
from sqlalchemy.pool import StaticPool

from backend.api_data import main as main_module
from backend.api_data.main import app, get_session
from data_pipeline import config
from data_pipeline.database import Base, IndicateurHebdo, Region, SemaineEpidemio


@pytest.fixture()
def session_factory():
    # Base SQLite en mémoire (pas de vrai PostgreSQL en test) — mêmes
    # modèles SQLAlchemy (`Base`), donc mêmes tables, mêmes contraintes.
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@pytest.fixture()
def client(session_factory, monkeypatch):
    def _get_session_override():
        # Remplace la dépendance get_session() de l'API par une session
        # SQLite de test, sans toucher au reste du code de l'API.
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_session] = _get_session_override
    # Le vrai PostgreSQL n'est pas disponible en test : le schéma SQLite est
    # déjà créé ci-dessus (session_factory), pas besoin de l'événement de
    # démarrage réel (qui viserait le vrai PostgreSQL, cf. INCIDENTS.md).
    monkeypatch.setattr(main_module, "init_postgres_schema", lambda: None)
    with TestClient(app) as test_client:
        yield test_client
    # Nettoie l'override pour ne pas affecter d'autres tests.
    app.dependency_overrides.clear()


@pytest.fixture()
def jeu_de_donnees(session_factory):
    # Insère une région et 3 semaines d'indicateurs, utilisées par la
    # plupart des tests de ce module (pagination, filtre région...).
    with session_factory() as session:
        region = Region(code_insee="75", nom="Nouvelle-Aquitaine")
        session.add(region)
        session.flush()

        for i in range(3):
            semaine = SemaineEpidemio(
                annee=2024,
                numero_semaine_iso=i + 1,
                date_debut=dt.date(2024, 1, 1) + dt.timedelta(weeks=i),
                date_fin=dt.date(2024, 1, 7) + dt.timedelta(weeks=i),
            )
            session.add(semaine)
            session.flush()
            session.add(
                IndicateurHebdo(
                    region_id=region.id,
                    semaine_id=semaine.id,
                    incidence_grippe_sentinelles=10.0 + i,
                )
            )
        session.commit()
    return {"region_code_insee": "75"}


@pytest.fixture(autouse=True)
def cle_api_de_test(monkeypatch):
    # Applique automatiquement une clé API de test à tous les tests de ce
    # module (autouse=True), pour ne pas la répéter dans chaque fixture.
    monkeypatch.setattr(config, "API_SECRET_KEY", "cle-de-test")
    yield
