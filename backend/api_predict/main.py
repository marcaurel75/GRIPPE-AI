"""API exposant NOTRE modèle entraîné (C9) — POST /predict.

Expose la Brique 1 (modèle XGBoost, cf. docs/architecture.md §2). Ne fait
QUE de la prévision chiffrée à partir des données récentes ; l'explication
en langage naturel est le rôle de la Brique 2 (agent, Phase 3), qui appelle
cette API comme un outil (`get_forecast`) plutôt que de deviner un chiffre.
"""
from __future__ import annotations

import datetime as dt
import logging
from contextlib import asynccontextmanager

import joblib
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api_predict.auth import verifier_cle_api
from backend.api_predict.schemas import PredictionRequest, PredictionResponse
from data_pipeline.aggregation.weekly_regional import calendrier_part_academies_en_vacances
from data_pipeline.db import get_postgres_session, init_postgres_schema
from data_pipeline.models import IndicateurHebdo, Prevision, Region, SemaineEpidemio
from model import registry
from model.features import COLONNES_FEATURES, construire_vecteur_inference, semaine_suivante

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_postgres_schema()
    yield


app = FastAPI(
    title="ÉpiScope — API de prévision",
    description="Expose le modèle XGBoost entraîné (Brique 1) : prévision de l'incidence grippe à S+1 par région.",
    version="0.1.0",
    lifespan=lifespan,
)
# Cf. backend/api_data/main.py pour la justification (bug réel, INCIDENTS.md).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["POST"],
    allow_headers=["X-API-Key", "Content-Type"],
)
Instrumentator().instrument(app).expose(app)  # GET /metrics (C20)


N_SEMAINES_HISTORIQUE = 6  # >= 4 requis par construire_vecteur_inference (lags + moyenne mobile)


def get_session():
    session = get_postgres_session()
    try:
        yield session
    finally:
        session.close()


@app.get("/health")
def health() -> dict:
    version = registry.version_production()
    return {"statut": "ok", "version_modele_en_production": version}


def _charger_historique_region(session: Session, region_code_insee: str) -> pd.DataFrame:
    # Le Réseau Sentinelles publie avec un délai : la toute dernière semaine
    # ISO présente dans indicateur_hebdo peut n'avoir que météo/urgences déjà
    # ingérées, pas encore l'incidence. On ne considère "la semaine S"
    # (dernière semaine connue) que parmi celles où l'incidence grippe est
    # réellement publiée — sinon "S" serait une semaine incomplète, et la
    # prévision porterait sur la mauvaise cible. Bug réel détecté lors du
    # premier test contre PostgreSQL en conditions réelles (cf. INCIDENTS.md).
    stmt = (
        select(IndicateurHebdo, SemaineEpidemio)
        .join(Region, IndicateurHebdo.region_id == Region.id)
        .join(SemaineEpidemio, IndicateurHebdo.semaine_id == SemaineEpidemio.id)
        .where(Region.code_insee == region_code_insee, IndicateurHebdo.incidence_grippe_sentinelles.isnot(None))
        .order_by(SemaineEpidemio.annee.desc(), SemaineEpidemio.numero_semaine_iso.desc())
        .limit(N_SEMAINES_HISTORIQUE)
    )
    lignes = session.execute(stmt).all()
    if not lignes:
        return pd.DataFrame()

    donnees = [
        {
            "region_code_insee": region_code_insee,
            "annee": s.annee,
            "numero_semaine_iso": s.numero_semaine_iso,
            "incidence_grippe_sentinelles": ih.incidence_grippe_sentinelles,
            "incidence_ira_sentinelles": ih.incidence_ira_sentinelles,
            "incidence_gastro_sentinelles": ih.incidence_gastro_sentinelles,
            "temperature_moyenne": ih.temperature_moyenne,
            "humidite_moyenne": ih.humidite_moyenne,
            "part_academies_en_vacances": ih.part_academies_en_vacances,
        }
        for ih, s in lignes
    ]
    df = pd.DataFrame(donnees).sort_values(["annee", "numero_semaine_iso"]).reset_index(drop=True)
    return df


def _get_or_create_semaine(session: Session, annee: int, numero_semaine_iso: int) -> SemaineEpidemio:
    semaine = session.scalar(
        select(SemaineEpidemio).where(SemaineEpidemio.annee == annee, SemaineEpidemio.numero_semaine_iso == numero_semaine_iso)
    )
    if semaine:
        return semaine
    debut = dt.date.fromisocalendar(annee, numero_semaine_iso, 1)
    fin = dt.date.fromisocalendar(annee, numero_semaine_iso, 7)
    semaine = SemaineEpidemio(annee=annee, numero_semaine_iso=numero_semaine_iso, date_debut=debut, date_fin=fin)
    session.add(semaine)
    session.flush()
    return semaine


@app.post("/predict", response_model=PredictionResponse, dependencies=[Depends(verifier_cle_api)])
def predire(requete: PredictionRequest, session: Session = Depends(get_session)) -> PredictionResponse:
    version = registry.version_production()
    if version is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Aucune version du modèle n'est actuellement en production (gate de non-régression, cf. model/train.py). "
            "Voir model/registry.py pour la liste des versions entraînées.",
        )

    region = session.scalar(select(Region).where(Region.code_insee == requete.region_code_insee))
    if region is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Région inconnue : {requete.region_code_insee}")

    historique = _charger_historique_region(session, requete.region_code_insee)
    if len(historique) < 4:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Historique insuffisant pour '{requete.region_code_insee}' ({len(historique)} semaine(s) disponible(s), 4 minimum).",
        )

    derniere = historique.iloc[-1]
    annee_cible, semaine_cible = semaine_suivante(int(derniere["annee"]), int(derniere["numero_semaine_iso"]))
    part_vacances_cible = calendrier_part_academies_en_vacances(requete.region_code_insee, annee_cible, semaine_cible)

    vecteur = construire_vecteur_inference(historique, part_vacances_cible)
    manquantes = [c for c in COLONNES_FEATURES if pd.isna(vecteur[c])]
    if manquantes:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Données manquantes pour construire la prévision de '{requete.region_code_insee}' : {manquantes}.",
        )

    modele = joblib.load(registry.chemin_modele(version))
    X = pd.DataFrame([vecteur[COLONNES_FEATURES].to_dict()])[COLONNES_FEATURES]
    prediction = float(modele.predict(X)[0])

    metadata = registry.metadata_version(version) or {}
    rmse_test = metadata.get("metriques_test", {}).get("rmse", 0.0)
    borne_basse = max(0.0, prediction - 1.64 * rmse_test)
    borne_haute = prediction + 1.64 * rmse_test

    semaine_obj = _get_or_create_semaine(session, annee_cible, semaine_cible)
    # upsert portable (sans syntaxe ON CONFLICT propre à PostgreSQL) : la
    # contrainte d'unicité uq_prevision (region_id, semaine_id, version_modele)
    # garantit qu'il n'existe qu'une ligne à mettre à jour ou créer.
    existante = session.scalar(
        select(Prevision).where(
            Prevision.region_id == region.id,
            Prevision.semaine_id == semaine_obj.id,
            Prevision.version_modele == version,
        )
    )
    if existante:
        existante.incidence_grippe_prevue = prediction
        existante.intervalle_confiance_bas = borne_basse
        existante.intervalle_confiance_haut = borne_haute
    else:
        session.add(
            Prevision(
                region_id=region.id,
                semaine_id=semaine_obj.id,
                incidence_grippe_prevue=prediction,
                intervalle_confiance_bas=borne_basse,
                intervalle_confiance_haut=borne_haute,
                version_modele=version,
            )
        )
    session.commit()

    return PredictionResponse(
        region_code_insee=requete.region_code_insee,
        annee_cible=annee_cible,
        numero_semaine_iso_cible=semaine_cible,
        incidence_grippe_prevue=prediction,
        intervalle_confiance_bas=borne_basse,
        intervalle_confiance_haut=borne_haute,
        version_modele=version,
    )
