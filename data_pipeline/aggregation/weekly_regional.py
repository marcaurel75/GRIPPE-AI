"""Agrégation temporelle hebdomadaire x géographique régionale (C3).

Lit les données quasi brutes de DuckDB (une ligne par source par
observation), les met toutes au même grain (région x semaine ISO), les
combine (incidence Sentinelles x urgences/SOS Médecins x météo x
calendrier), et écrit le résultat dans la table PostgreSQL
`indicateur_hebdo`, qui alimente l'API GET /data (C5) et servira de base au
feature engineering du modèle (Phase 2).
"""
from __future__ import annotations

import datetime as dt
import json
import logging

import pandas as pd
from sqlalchemy.dialects.postgresql import insert as pg_insert

from data_pipeline import config
from data_pipeline.db import get_duckdb_connection, get_postgres_session, init_postgres_schema
from data_pipeline.models import IndicateurHebdo, Region, SemaineEpidemio

logger = logging.getLogger(__name__)

COLONNES_INDICATEUR = [
    "incidence_grippe_sentinelles",
    "incidence_ira_sentinelles",
    "incidence_gastro_sentinelles",
    "taux_passages_urgences_grippe",
    "taux_actes_sos_medecins_grippe",
    "taux_passages_urgences_ira",
    "taux_actes_sos_medecins_ira",
    "taux_passages_urgences_gastro",
    "taux_actes_sos_medecins_gastro",
    "temperature_moyenne",
    "humidite_moyenne",
    "part_academies_en_vacances",
]


def _semaine_bounds(annee: int, semaine: int) -> tuple[dt.date, dt.date]:
    debut = dt.date.fromisocalendar(int(annee), int(semaine), 1)
    fin = dt.date.fromisocalendar(int(annee), int(semaine), 7)
    return debut, fin


def _load_sentinelles(con) -> pd.DataFrame:
    df = con.execute(
        "SELECT indicateur_libelle, semaine, region_code_insee, incidence_100k FROM raw_sentinelles"
    ).fetchdf()
    if df.empty:
        return pd.DataFrame(columns=["region_code_insee", "annee", "numero_semaine_iso"])
    df["annee"] = (df["semaine"] // 100).astype(int)
    df["numero_semaine_iso"] = (df["semaine"] % 100).astype(int)
    pivot = df.pivot_table(
        index=["region_code_insee", "annee", "numero_semaine_iso"],
        columns="indicateur_libelle",
        values="incidence_100k",
        aggfunc="mean",
    ).reset_index()
    return pivot.rename(
        columns={
            "grippe": "incidence_grippe_sentinelles",
            "ira": "incidence_ira_sentinelles",
            "gastro": "incidence_gastro_sentinelles",
        }
    )


def _load_urgences(con) -> pd.DataFrame:
    df = con.execute(
        "SELECT pathologie, semaine, region_code_insee, taux_passages_urgences, taux_actes_sos_medecins FROM raw_urgences_spf"
    ).fetchdf()
    if df.empty:
        return pd.DataFrame(columns=["region_code_insee", "annee", "numero_semaine_iso"])
    df["annee"] = df["semaine"].str.slice(0, 4).astype(int)
    df["numero_semaine_iso"] = df["semaine"].str.slice(6, 8).astype(int)
    grouped = (
        df.groupby(["region_code_insee", "annee", "numero_semaine_iso", "pathologie"])
        .agg(taux_passages_urgences=("taux_passages_urgences", "mean"), taux_actes_sos_medecins=("taux_actes_sos_medecins", "mean"))
        .reset_index()
    )
    wide = grouped.pivot_table(
        index=["region_code_insee", "annee", "numero_semaine_iso"],
        columns="pathologie",
        values=["taux_passages_urgences", "taux_actes_sos_medecins"],
    )
    wide.columns = [f"{metric}_{pathologie}" for metric, pathologie in wide.columns]
    return wide.reset_index()


def _load_meteo(con) -> pd.DataFrame:
    df = con.execute("SELECT region_code_insee, date, temperature_moyenne, humidite_moyenne FROM raw_meteo").fetchdf()
    if df.empty:
        return pd.DataFrame(columns=["region_code_insee", "annee", "numero_semaine_iso"])
    iso = pd.to_datetime(df["date"]).dt.isocalendar()
    df["annee"] = iso["year"].astype(int)
    df["numero_semaine_iso"] = iso["week"].astype(int)
    return (
        df.groupby(["region_code_insee", "annee", "numero_semaine_iso"])
        .agg(temperature_moyenne=("temperature_moyenne", "mean"), humidite_moyenne=("humidite_moyenne", "mean"))
        .reset_index()
    )


def _academies_par_region() -> dict[str, list[str]]:
    ref = json.loads((config.REPO_ROOT / "data_pipeline" / "reference" / "academies_regions.json").read_text(encoding="utf-8"))
    par_region: dict[str, list[str]] = {}
    for academie, region in ref["academies"].items():
        par_region.setdefault(region, []).append(academie)
    return par_region


def _load_calendrier(con, grille: pd.DataFrame) -> pd.DataFrame:
    """Calcule, pour chaque (région, semaine) de la grille, la proportion des
    académies de la région en vacances (voir data_pipeline/models.py pour la
    justification de cette proportion plutôt qu'un booléen)."""
    df = con.execute(
        "SELECT academie, region_code_insee, date_debut, date_fin FROM raw_calendrier_scolaire "
        "WHERE date_debut IS NOT NULL AND date_fin IS NOT NULL"
    ).fetchdf()
    academies_par_region = _academies_par_region()

    periodes_par_region: dict[str, list[tuple]] = {}
    if not df.empty:
        df["date_debut"] = pd.to_datetime(df["date_debut"]).dt.date
        df["date_fin"] = pd.to_datetime(df["date_fin"]).dt.date
        for region, sous in df.groupby("region_code_insee"):
            periodes_par_region[region] = list(zip(sous["academie"], sous["date_debut"], sous["date_fin"]))

    resultats = []
    for _, ligne in grille.iterrows():
        region = ligne["region_code_insee"]
        academies_region = academies_par_region.get(region, [])
        if not academies_region:
            part = None
        else:
            debut_semaine, fin_semaine = _semaine_bounds(ligne["annee"], ligne["numero_semaine_iso"])
            academies_en_vacances = {
                academie
                for academie, deb, fin in periodes_par_region.get(region, [])
                if deb <= fin_semaine and fin >= debut_semaine
            }
            part = len(academies_en_vacances & set(academies_region)) / len(academies_region)
        resultats.append(
            {"region_code_insee": region, "annee": ligne["annee"], "numero_semaine_iso": ligne["numero_semaine_iso"], "part_academies_en_vacances": part}
        )
    return pd.DataFrame(resultats)


def build_indicateur_hebdo() -> pd.DataFrame:
    con = get_duckdb_connection()
    try:
        sentinelles = _load_sentinelles(con)
        urgences = _load_urgences(con)
        meteo = _load_meteo(con)

        cle = ["region_code_insee", "annee", "numero_semaine_iso"]
        grille = pd.concat([sentinelles[cle], urgences[cle], meteo[cle]], ignore_index=True).drop_duplicates()
        if grille.empty:
            return grille

        resultat = grille.merge(sentinelles, on=cle, how="left").merge(urgences, on=cle, how="left").merge(meteo, on=cle, how="left")

        calendrier = _load_calendrier(con, grille)
        resultat = resultat.merge(calendrier, on=cle, how="left")

        for col in COLONNES_INDICATEUR:
            if col not in resultat.columns:
                resultat[col] = None

        return resultat.sort_values(cle).reset_index(drop=True)
    finally:
        con.close()


def upsert_postgres(df: pd.DataFrame) -> int:
    """Upsert région/semaine/indicateur_hebdo (idempotent : ré-exécutable sans doublons)."""
    if df.empty:
        return 0

    init_postgres_schema()
    n = 0
    with get_postgres_session() as session:
        regions_par_code = {r.code_insee: r.id for r in session.query(Region).all()}

        semaines_uniques = df[["annee", "numero_semaine_iso"]].drop_duplicates()
        semaines_par_cle: dict[tuple[int, int], int] = {}
        existantes = {(s.annee, s.numero_semaine_iso): s.id for s in session.query(SemaineEpidemio).all()}
        for _, row in semaines_uniques.iterrows():
            cle = (int(row["annee"]), int(row["numero_semaine_iso"]))
            if cle in existantes:
                semaines_par_cle[cle] = existantes[cle]
                continue
            debut, fin = _semaine_bounds(*cle)
            semaine = SemaineEpidemio(annee=cle[0], numero_semaine_iso=cle[1], date_debut=debut, date_fin=fin)
            session.add(semaine)
            session.flush()
            semaines_par_cle[cle] = semaine.id
        session.commit()

        rows = []
        for _, row in df.iterrows():
            region_id = regions_par_code.get(row["region_code_insee"])
            semaine_id = semaines_par_cle.get((int(row["annee"]), int(row["numero_semaine_iso"])))
            if region_id is None or semaine_id is None:
                logger.warning("Ligne ignorée (région/semaine inconnue) : %s", row.to_dict())
                continue
            valeurs = {c: (None if pd.isna(row.get(c)) else float(row.get(c))) for c in COLONNES_INDICATEUR}
            rows.append({"region_id": region_id, "semaine_id": semaine_id, **valeurs})

        if rows:
            stmt = pg_insert(IndicateurHebdo).values(rows)
            update_cols = {c: stmt.excluded[c] for c in COLONNES_INDICATEUR}
            stmt = stmt.on_conflict_do_update(constraint="uq_indicateur_region_semaine", set_=update_cols)
            session.execute(stmt)
            session.commit()
            n = len(rows)

    logger.info("indicateur_hebdo : %d ligne(s) upsertée(s)", n)
    return n


def calendrier_part_academies_en_vacances(region_code_insee: str, annee: int, numero_semaine_iso: int) -> float | None:
    """Interrogation ponctuelle (hors traitement batch) : utilisée par l'API
    `/predict` (C9) pour connaître, au moment de l'inférence, la proportion
    d'académies de la région en vacances lors de la semaine CIBLE (S+1) —
    une information connue à l'avance (calendrier scolaire publié plusieurs
    mois avant), contrairement à la météo ou l'incidence de cette semaine,
    qui elles ne sont pas encore observées. `indicateur_hebdo` (PostgreSQL)
    ne contient pas encore de ligne pour une semaine future : on interroge
    donc directement DuckDB (source de vérité du calendrier)."""
    con = get_duckdb_connection()
    try:
        grille = pd.DataFrame([{"region_code_insee": region_code_insee, "annee": annee, "numero_semaine_iso": numero_semaine_iso}])
        resultat = _load_calendrier(con, grille)
        if resultat.empty:
            return None
        valeur = resultat.iloc[0]["part_academies_en_vacances"]
        return None if pd.isna(valeur) else float(valeur)
    finally:
        con.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    resultat = build_indicateur_hebdo()
    print(f"{len(resultat)} lignes (région x semaine) agrégées depuis DuckDB.")
    n = upsert_postgres(resultat)
    print(f"{n} lignes upsertées dans PostgreSQL (indicateur_hebdo).")
