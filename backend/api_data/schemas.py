from __future__ import annotations

import datetime as dt

from pydantic import BaseModel


class RegionOut(BaseModel):
    code_insee: str
    nom: str

    model_config = {"from_attributes": True}


class IndicateurHebdoOut(BaseModel):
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
    page: int
    page_size: int
    total: int
    resultats: list[IndicateurHebdoOut]
