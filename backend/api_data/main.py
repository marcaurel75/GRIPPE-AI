"""API du jeu de données ÉpiScope (C5) — fichier unique : auth, schémas
Pydantic, routes. GET /data/*, paginée et authentifiée par clé API (voir
docs/architecture.md §4).

Sert les données agrégées hebdo x régionales produites par
data_pipeline/aggregation/weekly_regional.py (C3). Ne traite aucune donnée
personnelle (voir docs/rgpd.md).
"""
from __future__ import annotations

import datetime as dt
# asynccontextmanager : permet d'écrire le cycle de vie (startup/shutdown)
# de l'application FastAPI comme une fonction avec un seul `yield`.
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
# Instrumentator : expose automatiquement des métriques Prometheus (nombre
# de requêtes, latence...) sur GET /metrics.
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel
# func : fonctions SQL (ici func.count() pour compter les résultats d'une
# requête paginée). select : construit une requête SELECT SQLAlchemy.
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from data_pipeline import config
from data_pipeline.database import IndicateurHebdo, Region, SemaineEpidemio, get_postgres_session, init_postgres_schema

# --- Authentification par clé API statique (voir docs/architecture.md §4
# pour la justification, volontairement simple pour ce projet à
# déploiement local) ---


def verifier_cle_api(x_api_key: str = Header(...)) -> None:
    # Comparaison simple attendu vs reçu ; utilisée comme dépendance FastAPI
    # sur chaque route protégée (voir `dependencies=[Depends(...)]` plus bas).
    if x_api_key != config.API_SECRET_KEY:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Clé API invalide ou manquante")


# --- Schémas Pydantic ---


class RegionOut(BaseModel):
    code_insee: str
    nom: str

    # Autorise Pydantic à lire les valeurs directement depuis un objet
    # SQLAlchemy (attributs Python), pas seulement depuis un dict.
    model_config = {"from_attributes": True}


class IndicateurHebdoOut(BaseModel):
    # Reflète les colonnes de la table pivot IndicateurHebdo, avec les
    # informations région/semaine dépliées pour rester lisible côté client
    # (pas besoin de suivre une clé étrangère).
    region_code_insee: str
    region_nom: str
    annee: int
    numero_semaine_iso: int
    date_debut_semaine: dt.date
    date_fin_semaine: dt.date
    incidence_grippe_sentinelles: float | None
    incidence_ira_sentinelles: float | None
    incidence_gastro_sentinelles: float | None
    taux_passages_urgences_grippe: float | None
    taux_actes_sos_medecins_grippe: float | None
    taux_passages_urgences_ira: float | None
    taux_actes_sos_medecins_ira: float | None
    taux_passages_urgences_gastro: float | None
    taux_actes_sos_medecins_gastro: float | None
    temperature_moyenne: float | None
    humidite_moyenne: float | None
    part_academies_en_vacances: float | None


class PageIndicateurHebdo(BaseModel):
    # Enveloppe de pagination standard : la page demandée, sa taille, le
    # total de résultats disponibles, et les résultats de cette page.
    page: int
    page_size: int
    total: int
    resultats: list[IndicateurHebdoOut]


# --- API ---


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Idempotent : crée les tables si absentes et amorce le référentiel des
    # régions (data_pipeline.database.init_postgres_schema). Utile en développement
    # comme au démarrage d'un conteneur (C19) sur une base neuve.
    init_postgres_schema()
    # Rend la main à FastAPI : tout ce qui est avant `yield` s'exécute au
    # démarrage, tout ce qui serait après s'exécuterait à l'arrêt (rien ici).
    yield


app = FastAPI(
    title="ÉpiScope — API du jeu de données",
    description="Indicateurs hebdomadaires régionaux : incidence Sentinelles x urgences/SOS Médecins x météo x calendrier scolaire.",
    version="0.1.0",
    lifespan=lifespan,
)
# Le frontend (React/Vite, C17) tourne sur une origine différente (localhost:3000
# via Docker, localhost:5173 en dev) : sans CORS, le navigateur bloque les
# appels — bug réel détecté lors du premier test du dashboard en conditions
# réelles (docker compose complet), voir INCIDENTS.md.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["X-API-Key", "Content-Type"],
)
Instrumentator().instrument(app).expose(app)  # GET /metrics (C20)


def get_session():
    # Dépendance FastAPI : ouvre une session par requête, la ferme
    # systématiquement après (même en cas d'exception), via `yield`.
    session = get_postgres_session()
    try:
        yield session
    finally:
        session.close()


@app.get("/health")
def health() -> dict:
    return {"statut": "ok"}


@app.get("/data/regions", response_model=list[RegionOut], dependencies=[Depends(verifier_cle_api)])
def lister_regions(session: Session = Depends(get_session)) -> list[Region]:
    # Toutes les régions, triées par code INSEE pour un ordre stable.
    return session.scalars(select(Region).order_by(Region.code_insee)).all()


@app.get("/data/indicateurs", response_model=PageIndicateurHebdo, dependencies=[Depends(verifier_cle_api)])
def lister_indicateurs(
    region: str | None = Query(None, description="Code INSEE région (ex: '75')"),
    annee: int | None = Query(None, description="Filtrer sur une année donnée"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    session: Session = Depends(get_session),
) -> PageIndicateurHebdo:
    # Requête de base : jointure indicateur_hebdo x region x semaine_epidemio.
    stmt = select(IndicateurHebdo, Region, SemaineEpidemio).join(Region).join(SemaineEpidemio)
    if region:
        stmt = stmt.where(Region.code_insee == region)
    if annee:
        stmt = stmt.where(SemaineEpidemio.annee == annee)

    # Compte le nombre total de résultats correspondant aux filtres (avant
    # pagination), nécessaire pour renseigner `total` dans la réponse.
    total = session.scalar(select(func.count()).select_from(stmt.subquery()))

    # Le plus récent d'abord : page 1 doit donner les dernières semaines connues
    # (attendu par le dashboard et par l'outil get_incidence de l'agent, cf.
    # backend/agent/tools.py) — pas les plus anciennes d'un historique qui
    # remonte réellement à 1984 pour Sentinelles (bug réel, cf. INCIDENTS.md).
    stmt = (
        stmt.order_by(SemaineEpidemio.annee.desc(), SemaineEpidemio.numero_semaine_iso.desc(), Region.code_insee)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    lignes = session.execute(stmt).all()

    # Transforme chaque triplet (indicateur, région, semaine) en un objet de
    # sortie "à plat", plus pratique à consommer côté client.
    resultats = [
        IndicateurHebdoOut(
            region_code_insee=r.code_insee,
            region_nom=r.nom,
            annee=s.annee,
            numero_semaine_iso=s.numero_semaine_iso,
            date_debut_semaine=s.date_debut,
            date_fin_semaine=s.date_fin,
            incidence_grippe_sentinelles=ih.incidence_grippe_sentinelles,
            incidence_ira_sentinelles=ih.incidence_ira_sentinelles,
            incidence_gastro_sentinelles=ih.incidence_gastro_sentinelles,
            taux_passages_urgences_grippe=ih.taux_passages_urgences_grippe,
            taux_actes_sos_medecins_grippe=ih.taux_actes_sos_medecins_grippe,
            taux_passages_urgences_ira=ih.taux_passages_urgences_ira,
            taux_actes_sos_medecins_ira=ih.taux_actes_sos_medecins_ira,
            taux_passages_urgences_gastro=ih.taux_passages_urgences_gastro,
            taux_actes_sos_medecins_gastro=ih.taux_actes_sos_medecins_gastro,
            temperature_moyenne=ih.temperature_moyenne,
            humidite_moyenne=ih.humidite_moyenne,
            part_academies_en_vacances=ih.part_academies_en_vacances,
        )
        for ih, r, s in lignes
    ]

    return PageIndicateurHebdo(page=page, page_size=page_size, total=total, resultats=resultats)
