"""Agrégation temporelle hebdomadaire x géographique régionale (C3).

Lit les données quasi brutes de DuckDB (une ligne par source par
observation), les met toutes au même grain (région x semaine ISO), les
combine (incidence Sentinelles x urgences/SOS Médecins x météo x
calendrier), et écrit le résultat dans la table PostgreSQL
`indicateur_hebdo`, qui alimente l'API GET /data (C5) et servira de base au
feature engineering du modèle (Phase 2).
"""
from __future__ import annotations

# datetime : calcul des bornes (lundi-dimanche) d'une semaine ISO.
import datetime as dt
# json : lecture du référentiel académies -> régions.
import json
import logging

# pandas : toute la manipulation tabulaire (pivot, groupby, merge) ci-dessous.
import pandas as pd
# text() : enveloppe une chaîne SQL brute pour qu'elle soit exécutable via
# une connexion SQLAlchemy (pd.read_sql, session.execute...).
from sqlalchemy import text
# insert() spécifique PostgreSQL : permet la clause ON CONFLICT (upsert),
# absente du insert() générique SQLAlchemy.
from sqlalchemy.dialects.postgresql import insert as pg_insert

from data_pipeline import config
# Modèles PostgreSQL (IndicateurHebdo, Region, SemaineEpidemio),
# duckdb_connection (lecture DuckDB via SQLAlchemy) et les fonctions
# PostgreSQL (get_postgres_session, init_postgres_schema).
from data_pipeline.database import IndicateurHebdo, Region, SemaineEpidemio, duckdb_connection, get_postgres_session, init_postgres_schema

logger = logging.getLogger(__name__)

# Liste des colonnes "valeur" de la table pivot indicateur_hebdo — réutilisée
# à plusieurs endroits (garantir les colonnes présentes même si vides,
# construire le dict de mise à jour lors de l'upsert PostgreSQL).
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
    # Jour 1 (lundi) et jour 7 (dimanche) de la semaine ISO donnée.
    debut = dt.date.fromisocalendar(int(annee), int(semaine), 1)
    fin = dt.date.fromisocalendar(int(annee), int(semaine), 7)
    return debut, fin


def _load_sentinelles(con) -> pd.DataFrame:
    # Charge les 4 colonnes utiles de la table brute DuckDB dans un DataFrame pandas.
    df = pd.read_sql(text("SELECT indicateur_libelle, semaine, region_code_insee, incidence_100k FROM raw_sentinelles"), con)
    if df.empty:
        # Rien en base : renvoie un DataFrame vide mais avec les colonnes clé
        # attendues, pour que les merge() plus bas ne cassent pas.
        return pd.DataFrame(columns=["region_code_insee", "annee", "numero_semaine_iso"])
    # `semaine` est stockée au format AAAASS (ex: 202502) : division entière
    # pour l'année, modulo 100 pour le numéro de semaine.
    df["annee"] = (df["semaine"] // 100).astype(int)
    df["numero_semaine_iso"] = (df["semaine"] % 100).astype(int)
    # Passe d'un format "long" (une ligne par indicateur) à "large" (une
    # colonne par indicateur), en moyennant les doublons éventuels.
    pivot = df.pivot_table(
        index=["region_code_insee", "annee", "numero_semaine_iso"],
        columns="indicateur_libelle",
        values="incidence_100k",
        aggfunc="mean",
    ).reset_index()
    # Renomme les colonnes générées par le pivot ('grippe', 'ira', 'gastro')
    # avec des noms explicites correspondant au schéma indicateur_hebdo.
    return pivot.rename(
        columns={
            "grippe": "incidence_grippe_sentinelles",
            "ira": "incidence_ira_sentinelles",
            "gastro": "incidence_gastro_sentinelles",
        }
    )


def _load_urgences(con) -> pd.DataFrame:
    df = pd.read_sql(
        text("SELECT pathologie, semaine, region_code_insee, taux_passages_urgences, taux_actes_sos_medecins FROM raw_urgences_spf"), con
    )
    if df.empty:
        return pd.DataFrame(columns=["region_code_insee", "annee", "numero_semaine_iso"])
    # `semaine` est au format ISO 'AAAA-Snn' : découpe la chaîne pour extraire
    # année (4 premiers caractères) et numéro de semaine (2 après le "-S").
    df["annee"] = df["semaine"].str.slice(0, 4).astype(int)
    df["numero_semaine_iso"] = df["semaine"].str.slice(6, 8).astype(int)
    # Moyenne des taux par (région, semaine, pathologie) — au cas où
    # plusieurs lignes brutes existeraient pour la même clé.
    grouped = (
        df.groupby(["region_code_insee", "annee", "numero_semaine_iso", "pathologie"])
        .agg(taux_passages_urgences=("taux_passages_urgences", "mean"), taux_actes_sos_medecins=("taux_actes_sos_medecins", "mean"))
        .reset_index()
    )
    # Passe au format large : une colonne par (métrique, pathologie), ex:
    # taux_passages_urgences_grippe, taux_actes_sos_medecins_ira...
    wide = grouped.pivot_table(
        index=["region_code_insee", "annee", "numero_semaine_iso"],
        columns="pathologie",
        values=["taux_passages_urgences", "taux_actes_sos_medecins"],
    )
    # Le pivot ci-dessus produit des colonnes multi-niveaux (métrique,
    # pathologie) : on les aplatit en un seul nom "métrique_pathologie".
    wide.columns = [f"{metric}_{pathologie}" for metric, pathologie in wide.columns]
    return wide.reset_index()


def _load_meteo(con) -> pd.DataFrame:
    df = pd.read_sql(text("SELECT region_code_insee, date, temperature_moyenne, humidite_moyenne FROM raw_meteo"), con)
    if df.empty:
        return pd.DataFrame(columns=["region_code_insee", "annee", "numero_semaine_iso"])
    # Convertit chaque date quotidienne en (année ISO, numéro de semaine ISO).
    iso = pd.to_datetime(df["date"]).dt.isocalendar()
    df["annee"] = iso["year"].astype(int)
    df["numero_semaine_iso"] = iso["week"].astype(int)
    # Moyenne des relevés quotidiens (par station, potentiellement plusieurs
    # par région) sur la semaine, par région.
    return (
        df.groupby(["region_code_insee", "annee", "numero_semaine_iso"])
        .agg(temperature_moyenne=("temperature_moyenne", "mean"), humidite_moyenne=("humidite_moyenne", "mean"))
        .reset_index()
    )


def _academies_par_region() -> dict[str, list[str]]:
    # Charge le référentiel académie -> région, puis l'inverse en région ->
    # liste d'académies (nécessaire pour calculer une proportion par région).
    ref = json.loads((config.REPO_ROOT / "data_pipeline" / "reference" / "academies_regions.json").read_text(encoding="utf-8"))
    par_region: dict[str, list[str]] = {}
    for academie, region in ref["academies"].items():
        par_region.setdefault(region, []).append(academie)
    return par_region


def _load_calendrier(con, grille: pd.DataFrame) -> pd.DataFrame:
    """Calcule, pour chaque (région, semaine) de la grille, la proportion des
    académies de la région en vacances (voir data_pipeline/database.py pour la
    justification de cette proportion plutôt qu'un booléen)."""
    # Charge toutes les périodes de vacances connues (académie + dates de début/fin).
    df = pd.read_sql(
        text(
            "SELECT academie, region_code_insee, date_debut, date_fin FROM raw_calendrier_scolaire "
            "WHERE date_debut IS NOT NULL AND date_fin IS NOT NULL"
        ),
        con,
    )
    academies_par_region = _academies_par_region()

    # Regroupe les périodes de vacances par région, sous forme de liste de
    # tuples (académie, date_debut, date_fin) — pratique à parcourir ensuite.
    periodes_par_region: dict[str, list[tuple]] = {}
    if not df.empty:
        df["date_debut"] = pd.to_datetime(df["date_debut"]).dt.date
        df["date_fin"] = pd.to_datetime(df["date_fin"]).dt.date
        for region, sous in df.groupby("region_code_insee"):
            periodes_par_region[region] = list(zip(sous["academie"], sous["date_debut"], sous["date_fin"]))

    # Pour chaque ligne de la grille (une par région x semaine à couvrir),
    # calcule la proportion d'académies de cette région en vacances au moins
    # un jour de la semaine considérée.
    resultats = []
    for _, ligne in grille.iterrows():
        region = ligne["region_code_insee"]
        academies_region = academies_par_region.get(region, [])
        if not academies_region:
            # Région sans académie connue (ne devrait pas arriver en usage
            # normal) : proportion non calculable.
            part = None
        else:
            debut_semaine, fin_semaine = _semaine_bounds(ligne["annee"], ligne["numero_semaine_iso"])
            # Une académie est "en vacances cette semaine" si sa période de
            # vacances chevauche la semaine (intersection de deux intervalles
            # de dates).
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
    # Une seule connexion DuckDB (via SQLAlchemy) réutilisée pour les 4 lectures.
    with duckdb_connection() as con:
        sentinelles = _load_sentinelles(con)
        urgences = _load_urgences(con)
        meteo = _load_meteo(con)

        # Grille de toutes les combinaisons (région, année, semaine)
        # observées par au moins une des 3 sources — sert de base pour les
        # jointures "left" ci-dessous (aucune source n'est perdue).
        cle = ["region_code_insee", "annee", "numero_semaine_iso"]
        grille = pd.concat([sentinelles[cle], urgences[cle], meteo[cle]], ignore_index=True).drop_duplicates()
        if grille.empty:
            return grille

        # Jointure des 3 sources sur la grille commune : chaque ligne de la
        # grille récupère les valeurs Sentinelles/urgences/météo si elles
        # existent pour cette (région, semaine), sinon NaN.
        resultat = grille.merge(sentinelles, on=cle, how="left").merge(urgences, on=cle, how="left").merge(meteo, on=cle, how="left")

        # Le calendrier scolaire se calcule différemment (proportion dérivée
        # de périodes, pas une simple jointure) : traité à part puis fusionné.
        calendrier = _load_calendrier(con, grille)
        resultat = resultat.merge(calendrier, on=cle, how="left")

        # Garantit que toutes les colonnes attendues existent, même si aucune
        # source ne les a fournies (colonne entièrement vide plutôt qu'absente).
        for col in COLONNES_INDICATEUR:
            if col not in resultat.columns:
                resultat[col] = None

        # Tri chronologique par région, pour un résultat stable et lisible.
        return resultat.sort_values(cle).reset_index(drop=True)


def upsert_postgres(df: pd.DataFrame) -> int:
    """Upsert région/semaine/indicateur_hebdo (idempotent : ré-exécutable sans doublons)."""
    if df.empty:
        return 0

    # S'assure que les tables PostgreSQL existent avant d'écrire dedans.
    init_postgres_schema()
    n = 0
    with get_postgres_session() as session:
        # Dictionnaires de correspondance code -> id, pour convertir les
        # codes INSEE/numéros de semaine du DataFrame en clés étrangères
        # (region_id, semaine_id) attendues par la table indicateur_hebdo.
        regions_par_code = {r.code_insee: r.id for r in session.query(Region).all()}

        # Étape 1 : s'assurer que toutes les semaines présentes dans `df`
        # existent en base (les créer si besoin) avant d'insérer les indicateurs.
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
            # flush() écrit l'INSERT immédiatement (sans commit) pour obtenir
            # l'id auto-généré de la nouvelle semaine, réutilisable tout de
            # suite dans semaines_par_cle.
            session.flush()
            semaines_par_cle[cle] = semaine.id
        session.commit()

        # Étape 2 : construit la liste des lignes à upserter dans
        # indicateur_hebdo, en résolvant région/semaine vers leurs id.
        rows = []
        for _, row in df.iterrows():
            region_id = regions_par_code.get(row["region_code_insee"])
            semaine_id = semaines_par_cle.get((int(row["annee"]), int(row["numero_semaine_iso"])))
            if region_id is None or semaine_id is None:
                # Région ou semaine non résolue (ex: code région hors du
                # référentiel des 13 régions métropolitaines) : ligne ignorée
                # plutôt que de faire échouer tout l'upsert.
                logger.warning("Ligne ignorée (région/semaine inconnue) : %s", row.to_dict())
                continue
            # Remplace les NaN pandas par None (compatible SQL NULL) pour
            # chaque colonne indicateur.
            valeurs = {c: (None if pd.isna(row.get(c)) else float(row.get(c))) for c in COLONNES_INDICATEUR}
            rows.append({"region_id": region_id, "semaine_id": semaine_id, **valeurs})

        if rows:
            # INSERT ... ON CONFLICT DO UPDATE : insère les nouvelles lignes,
            # mais met à jour les colonnes indicateur si la ligne
            # (region_id, semaine_id) existe déjà — c'est ce qui rend cette
            # fonction idempotente (ré-exécutable sans dupliquer).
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
    # read_only=True : cette fonction ne fait que lire, jamais écrire.
    with duckdb_connection(read_only=True) as con:
        # Grille d'une seule ligne (la région/semaine demandée), pour
        # réutiliser _load_calendrier sans dupliquer sa logique.
        grille = pd.DataFrame([{"region_code_insee": region_code_insee, "annee": annee, "numero_semaine_iso": numero_semaine_iso}])
        resultat = _load_calendrier(con, grille)
        if resultat.empty:
            return None
        valeur = resultat.iloc[0]["part_academies_en_vacances"]
        return None if pd.isna(valeur) else float(valeur)


if __name__ == "__main__":
    # Point d'entrée CLI : `python -m data_pipeline.aggregation.weekly_regional`
    # agrège puis upsert en une seule commande.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    resultat = build_indicateur_hebdo()
    print(f"{len(resultat)} lignes (région x semaine) agrégées depuis DuckDB.")
    n = upsert_postgres(resultat)
    print(f"{n} lignes upsertées dans PostgreSQL (indicateur_hebdo).")
