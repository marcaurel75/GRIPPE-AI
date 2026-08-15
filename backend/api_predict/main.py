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

# joblib : charge le modèle XGBoost entraîné (sérialisé sur disque).
import joblib
import pandas as pd
from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_pipeline import config
from data_pipeline.aggregation.weekly_regional import calendrier_part_academies_en_vacances
from data_pipeline.database import IndicateurHebdo, Prevision, Region, SemaineEpidemio, get_postgres_session, init_postgres_schema
# Alias `registry` : conserve le nom d'usage historique (registre de
# versions) même si tout est désormais dans model/model.py.
from model import model as registry
from model.model import COLONNES_FEATURES, construire_vecteur_inference, semaine_suivante

logger = logging.getLogger(__name__)

# --- Authentification par clé API statique (même mécanisme que backend/api_data,
# dupliqué plutôt que partagé : les deux API sont volontairement des services
# indépendants, cf. C9 vs C5 — voir docs/architecture.md §4) ---


def verifier_cle_api(x_api_key: str = Header(...)) -> None:
    if x_api_key != config.API_SECRET_KEY:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Clé API invalide ou manquante")


# --- Schémas Pydantic ---


class PredictionRequest(BaseModel):
    region_code_insee: str


class PredictionResponse(BaseModel):
    region_code_insee: str
    # Année et numéro de semaine ISO CIBLE (S+1) : la prévision porte sur la
    # semaine suivant la dernière semaine disponible en historique.
    annee_cible: int
    numero_semaine_iso_cible: int
    incidence_grippe_prevue: float
    intervalle_confiance_bas: float
    intervalle_confiance_haut: float
    # Trace quelle version du modèle a produit cette prévision (traçabilité).
    version_modele: str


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
    # Indique quelle version du modèle serait utilisée si /predict était
    # appelé maintenant — utile pour vérifier qu'un déploiement a bien pris
    # effet.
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

    # Transforme les lignes ORM en dicts "plats", prêts pour un DataFrame pandas.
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
    # Remet l'ordre chronologique croissant (la requête SQL les a triées en
    # ordre décroissant pour prendre les N dernières), requis par
    # construire_vecteur_inference (qui suppose l'ordre croissant).
    df = pd.DataFrame(donnees).sort_values(["annee", "numero_semaine_iso"]).reset_index(drop=True)
    return df


def _get_or_create_semaine(session: Session, annee: int, numero_semaine_iso: int) -> SemaineEpidemio:
    # Réutilise la semaine si elle existe déjà en base...
    semaine = session.scalar(
        select(SemaineEpidemio).where(SemaineEpidemio.annee == annee, SemaineEpidemio.numero_semaine_iso == numero_semaine_iso)
    )
    if semaine:
        return semaine
    # ...sinon la crée (cas fréquent ici : la semaine CIBLE S+1 est future,
    # donc jamais encore présente dans semaine_epidemio).
    debut = dt.date.fromisocalendar(annee, numero_semaine_iso, 1)
    fin = dt.date.fromisocalendar(annee, numero_semaine_iso, 7)
    semaine = SemaineEpidemio(annee=annee, numero_semaine_iso=numero_semaine_iso, date_debut=debut, date_fin=fin)
    session.add(semaine)
    # flush() écrit l'INSERT tout de suite pour obtenir l'id généré, sans
    # attendre un commit englobant.
    session.flush()
    return semaine


@app.post("/predict", response_model=PredictionResponse, dependencies=[Depends(verifier_cle_api)])
def predire(requete: PredictionRequest, session: Session = Depends(get_session)) -> PredictionResponse:
    # Étape 1 : y a-t-il un modèle utilisable ?
    version = registry.version_production()
    if version is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Aucune version du modèle n'est actuellement en production (gate de non-régression, cf. model/model.py). "
            "Voir model/model.py pour la liste des versions entraînées.",
        )

    # Étape 2 : la région demandée existe-t-elle ?
    region = session.scalar(select(Region).where(Region.code_insee == requete.region_code_insee))
    if region is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Région inconnue : {requete.region_code_insee}")

    # Étape 3 : a-t-on assez d'historique récent pour cette région ?
    historique = _charger_historique_region(session, requete.region_code_insee)
    if len(historique) < 4:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Historique insuffisant pour '{requete.region_code_insee}' ({len(historique)} semaine(s) disponible(s), 4 minimum).",
        )

    # Étape 4 : construit le vecteur de features pour la semaine suivant la
    # dernière semaine connue, en complétant avec le calendrier scolaire
    # (connu à l'avance) de la semaine cible.
    derniere = historique.iloc[-1]
    annee_cible, semaine_cible = semaine_suivante(int(derniere["annee"]), int(derniere["numero_semaine_iso"]))
    part_vacances_cible = calendrier_part_academies_en_vacances(requete.region_code_insee, annee_cible, semaine_cible)

    vecteur = construire_vecteur_inference(historique, part_vacances_cible)
    # Vérifie qu'aucune feature nécessaire n'est manquante avant d'appeler le modèle.
    manquantes = [c for c in COLONNES_FEATURES if pd.isna(vecteur[c])]
    if manquantes:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Données manquantes pour construire la prévision de '{requete.region_code_insee}' : {manquantes}.",
        )

    # Étape 5 : charge le modèle et prédit.
    modele = joblib.load(registry.chemin_modele(version))
    X = pd.DataFrame([vecteur[COLONNES_FEATURES].to_dict()])[COLONNES_FEATURES]
    prediction = float(modele.predict(X)[0])

    # Intervalle de confiance approximatif à ~90% (±1.64 écart-type),
    # construit à partir du RMSE mesuré en test lors de l'entraînement de
    # cette version — borne basse jamais négative (une incidence ne peut
    # pas être négative).
    metadata = registry.metadata_version(version) or {}
    rmse_test = metadata.get("metriques_test", {}).get("rmse", 0.0)
    borne_basse = max(0.0, prediction - 1.64 * rmse_test)
    borne_haute = prediction + 1.64 * rmse_test

    # Étape 6 : enregistre la prévision en base (upsert).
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
        # Une prévision existe déjà pour cette (région, semaine, version) :
        # on la met à jour plutôt que d'en créer une nouvelle (ré-appel
        # idempotent de /predict).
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
