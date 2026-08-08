from __future__ import annotations

from pydantic import BaseModel


class PredictionRequest(BaseModel):
    region_code_insee: str


class PredictionResponse(BaseModel):
    region_code_insee: str
    annee_cible: int
    numero_semaine_iso_cible: int
    incidence_grippe_prevue: float
    intervalle_confiance_bas: float
    intervalle_confiance_haut: float
    version_modele: str
