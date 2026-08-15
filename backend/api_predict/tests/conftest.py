from __future__ import annotations

import datetime as dt

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from xgboost import XGBRegressor

from backend.api_predict import main as main_module
from backend.api_predict.main import app, get_session
from data_pipeline import config
from data_pipeline.database import Base, IndicateurHebdo, Region, SemaineEpidemio
from model import model as registry
from model.model import COLONNES_FEATURES


@pytest.fixture()
def session_factory():
    # Base SQLite en mémoire, mêmes modèles/tables que la vraie base PostgreSQL.
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@pytest.fixture()
def registre_temporaire(tmp_path, monkeypatch):
    # Redirige le registre de modèles vers un dossier temporaire isolé.
    monkeypatch.setattr(registry, "ARTIFACTS_DIR", tmp_path)
    monkeypatch.setattr(registry, "REGISTRY_PATH", tmp_path / "registry.json")
    yield


@pytest.fixture()
def modele_en_production(registre_temporaire):
    """Un modèle jouet, réellement entraîné (pas un mock), enregistré et
    promu en production dans un registre temporaire — pour tester l'API
    sans dépendre du vrai modèle entraîné sur les données Sentinelles."""
    rng = np.random.default_rng(0)
    # Features aléatoires, cible = leur somme (signal trivial mais réel,
    # suffisant pour qu'XGBoost produise une vraie prédiction cohérente).
    X = pd.DataFrame(rng.normal(0, 1, (30, len(COLONNES_FEATURES))), columns=COLONNES_FEATURES)
    y = X.sum(axis=1)
    modele = XGBRegressor(n_estimators=5, max_depth=2)
    modele.fit(X, y)

    version = "v-test"
    dossier = registry.ARTIFACTS_DIR / version
    dossier.mkdir(parents=True, exist_ok=True)
    joblib.dump(modele, dossier / "model.joblib")
    metadata = {"version": version, "metriques_test": {"rmse": 1.0}}
    registry.enregistrer_version(version, metadata, promouvoir_en_production=True)
    return version


@pytest.fixture()
def client(session_factory, monkeypatch):
    def _get_session_override():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_session] = _get_session_override
    # le calendrier réel (DuckDB) n'est pas disponible en test : on fournit
    # une valeur neutre, seule la mécanique de l'API est testée ici.
    monkeypatch.setattr(main_module, "calendrier_part_academies_en_vacances", lambda region, annee, semaine: 0.0)
    # schéma SQLite déjà créé ci-dessus : pas besoin de l'événement de
    # démarrage réel (qui viserait le vrai PostgreSQL, cf. INCIDENTS.md).
    monkeypatch.setattr(main_module, "init_postgres_schema", lambda: None)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def region_avec_historique(session_factory):
    # 4 semaines consécutives complètes pour une région — le minimum requis
    # par construire_vecteur_inference().
    with session_factory() as session:
        region = Region(code_insee="75", nom="Nouvelle-Aquitaine")
        session.add(region)
        session.flush()

        base = dt.date(2026, 1, 5)  # lundi de la semaine ISO 2 de 2026
        for i in range(4):
            annee, semaine, _ = (base + dt.timedelta(weeks=i)).isocalendar()
            s = SemaineEpidemio(
                annee=annee,
                numero_semaine_iso=semaine,
                date_debut=base + dt.timedelta(weeks=i),
                date_fin=base + dt.timedelta(weeks=i, days=6),
            )
            session.add(s)
            session.flush()
            session.add(
                IndicateurHebdo(
                    region_id=region.id,
                    semaine_id=s.id,
                    incidence_grippe_sentinelles=50.0 + i * 5,
                    incidence_ira_sentinelles=20.0 + i,
                    incidence_gastro_sentinelles=10.0,
                    temperature_moyenne=5.0 + i,
                    humidite_moyenne=80.0,
                    part_academies_en_vacances=0.0,
                )
            )
        session.commit()
    return {"region_code_insee": "75"}


@pytest.fixture()
def region_avec_semaine_incomplete_en_fin(session_factory):
    """4 semaines complètes + 1 semaine la plus récente sans incidence
    Sentinelles (délai de publication réel observé en production) — voir
    INCIDENTS.md. La prévision doit se baser sur la dernière semaine
    COMPLÈTE, pas sur cette semaine incomplète."""
    with session_factory() as session:
        region = Region(code_insee="76", nom="Occitanie")
        session.add(region)
        session.flush()

        base = dt.date(2026, 1, 5)
        # 4 semaines complètes (incidence renseignée)...
        for i in range(4):
            annee, semaine, _ = (base + dt.timedelta(weeks=i)).isocalendar()
            s = SemaineEpidemio(
                annee=annee, numero_semaine_iso=semaine,
                date_debut=base + dt.timedelta(weeks=i), date_fin=base + dt.timedelta(weeks=i, days=6),
            )
            session.add(s)
            session.flush()
            session.add(
                IndicateurHebdo(
                    region_id=region.id, semaine_id=s.id,
                    incidence_grippe_sentinelles=50.0 + i * 5, incidence_ira_sentinelles=20.0 + i,
                    incidence_gastro_sentinelles=10.0, temperature_moyenne=5.0 + i, humidite_moyenne=80.0,
                    part_academies_en_vacances=0.0,
                )
            )

        # 5e semaine, la plus récente : météo/urgences déjà là, incidence pas encore publiée
        annee, semaine, _ = (base + dt.timedelta(weeks=4)).isocalendar()
        s_incomplete = SemaineEpidemio(
            annee=annee, numero_semaine_iso=semaine,
            date_debut=base + dt.timedelta(weeks=4), date_fin=base + dt.timedelta(weeks=4, days=6),
        )
        session.add(s_incomplete)
        session.flush()
        session.add(
            IndicateurHebdo(
                region_id=region.id, semaine_id=s_incomplete.id,
                incidence_grippe_sentinelles=None, incidence_ira_sentinelles=None, incidence_gastro_sentinelles=None,
                temperature_moyenne=9.0, humidite_moyenne=80.0, part_academies_en_vacances=0.0,
            )
        )
        session.commit()
    return {"region_code_insee": "76"}


@pytest.fixture()
def region_avec_historique_insuffisant(session_factory):
    # Une seule semaine connue : insuffisant pour construire les features
    # (4 semaines minimum requises).
    with session_factory() as session:
        region = Region(code_insee="93", nom="Provence-Alpes-Côte d'Azur")
        session.add(region)
        session.flush()
        s = SemaineEpidemio(annee=2026, numero_semaine_iso=2, date_debut=dt.date(2026, 1, 5), date_fin=dt.date(2026, 1, 11))
        session.add(s)
        session.flush()
        session.add(IndicateurHebdo(region_id=region.id, semaine_id=s.id, incidence_grippe_sentinelles=10.0))
        session.commit()
    return {"region_code_insee": "93"}


@pytest.fixture(autouse=True)
def cle_api_de_test(monkeypatch):
    monkeypatch.setattr(config, "API_SECRET_KEY", "cle-de-test")
    yield
