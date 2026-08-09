"""API du jeu de données ÉpiScope (C5) — GET /data/*, paginée et authentifiée
par clé API (voir backend/api_data/auth.py et docs/architecture.md §4).

Sert les données agrégées hebdo x régionales produites par
data_pipeline/aggregation/weekly_regional.py (C3). Ne traite aucune donnée
personnelle (voir docs/rgpd.md).
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.api_data.auth import verifier_cle_api
from backend.api_data.schemas import IndicateurHebdoOut, PageIndicateurHebdo, RegionOut
from data_pipeline.db import get_postgres_session, init_postgres_schema
from data_pipeline.models import IndicateurHebdo, Region, SemaineEpidemio


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Idempotent : crée les tables si absentes et amorce le référentiel des
    # régions (data_pipeline.db.init_postgres_schema). Utile en développement
    # comme au démarrage d'un conteneur (C19) sur une base neuve.
    init_postgres_schema()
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
    return session.scalars(select(Region).order_by(Region.code_insee)).all()


@app.get("/data/indicateurs", response_model=PageIndicateurHebdo, dependencies=[Depends(verifier_cle_api)])
def lister_indicateurs(
    region: str | None = Query(None, description="Code INSEE région (ex: '75')"),
    annee: int | None = Query(None, description="Filtrer sur une année donnée"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    session: Session = Depends(get_session),
) -> PageIndicateurHebdo:
    stmt = select(IndicateurHebdo, Region, SemaineEpidemio).join(Region).join(SemaineEpidemio)
    if region:
        stmt = stmt.where(Region.code_insee == region)
    if annee:
        stmt = stmt.where(SemaineEpidemio.annee == annee)

    total = session.scalar(select(func.count()).select_from(stmt.subquery()))

    stmt = (
        stmt.order_by(SemaineEpidemio.annee, SemaineEpidemio.numero_semaine_iso, Region.code_insee)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    lignes = session.execute(stmt).all()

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
