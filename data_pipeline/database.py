"""Base de données ÉpiScope, fichier unique : schéma PostgreSQL (SQLAlchemy,
C4) et connexions PostgreSQL/DuckDB (C2).

Le schéma PostgreSQL affine le modèle conceptuel de docs/modele-donnees.md
sur un point : la donnée de calendrier scolaire n'est pas stockée comme un
simple booléen "vacances oui/non" par région, car les zones A/B/C sont
définies par académie, et une région peut contenir plusieurs académies
(parfois dans des zones différentes — ex. Nouvelle-Aquitaine = académies de
Bordeaux, Limoges, Poitiers). `CALENDRIER_SCOLAIRE` reste donc au grain
académie ; l'agrégation hebdo/région (C3) calcule une proportion
`part_academies_en_vacances` (0 à 1) plutôt qu'un booléen, pour ne pas
fabriquer une fausse précision.

Toutes les données sont agrégées (hebdomadaire x région ou académie) —
aucune donnée individuelle, aucune donnée de santé nominative.

PostgreSQL comme DuckDB sont entièrement gérés via SQLAlchemy (engine,
Session, modèles déclaratifs) — aucun des deux ne passe par un driver natif
utilisé directement. Pour PostgreSQL : engine + Session + modèles ci-dessous.
Pour DuckDB (couche big data, données quasi brutes d'ingestion, séries
longues), via le dialecte `duckdb-engine` : l'écriture (C1,
data_pipeline/ingestion/*.py) passe par l'ORM (BaseDuckDB, modèles RawXxx,
duckdb_session()) ; la lecture (C2/C3, requêtes SQL directes + pandas, pas de
modèle objet nécessaire pour du OLAP en lecture seule) passe par une
connexion SQLAlchemy brute (duckdb_connection()) plutôt que par le module
`duckdb` importé directement.
"""
from __future__ import annotations

# datetime : types de date/heure Python, utilisés dans les colonnes
# `Mapped[dt.date]` / `Mapped[dt.datetime]` ci-dessous.
import datetime as dt
# json : lecture du référentiel régions.json (liste des régions à amorcer en base).
import json
# logging : journalisation (nombre de régions ajoutées, schéma DuckDB prêt, etc.).
import logging
# contextmanager : transforme une fonction génératrice (yield) en objet
# utilisable avec `with ... as ...` — utilisé par duckdb_session()/duckdb_connection().
from contextlib import contextmanager

# Types de colonnes SQL (Date, DateTime, Float, String...), Engine (le pool de
# connexions à une base), ForeignKey (clé étrangère), Integer, Sequence
# (compteur auto-incrémenté côté DuckDB), UniqueConstraint (contrainte
# d'unicité multi-colonnes), create_engine (fabrique un Engine), func (SQL
# functions, ex: func.now()).
from sqlalchemy import Date, DateTime, Engine, Float, ForeignKey, Integer, Sequence, String, UniqueConstraint, create_engine, func
# DeclarativeBase : classe de base dont hériteront nos modèles de table.
# Mapped/mapped_column : déclarent une colonne typée sur un modèle. Session :
# unité de travail ORM (une "conversation" avec la base : lire, ajouter,
# modifier, commit/rollback). relationship : lien objet entre deux modèles
# (ex: IndicateurHebdo.region).
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

# Config du projet (URL Postgres, chemin du fichier DuckDB, racine du repo).
from data_pipeline import config

# Logger nommé d'après ce module (data_pipeline.database), utilisé pour les
# messages d'information (référentiel régions amorcé, schéma DuckDB prêt...).
logger = logging.getLogger(__name__)


# --- PostgreSQL : schéma relationnel (SQLAlchemy) ---


class Base(DeclarativeBase):
    """Classe de base dont héritent tous les modèles PostgreSQL ci-dessous :
    hériter de `Base` est ce qui transforme une classe Python ordinaire en
    table SQL aux yeux de SQLAlchemy (le "mapping" objet-relationnel)."""

    pass


class Region(Base):
    # Nom de la table SQL réelle en base.
    __tablename__ = "region"

    # Clé primaire auto-incrémentée.
    id: Mapped[int] = mapped_column(primary_key=True)
    # Code INSEE de la région (ex: "75"), doit être unique, obligatoire.
    code_insee: Mapped[str] = mapped_column(String(2), unique=True, nullable=False)
    # Nom lisible de la région (ex: "Nouvelle-Aquitaine").
    nom: Mapped[str] = mapped_column(String(64), nullable=False)

    # Côté Python uniquement (pas une colonne SQL) : accès pratique à tous
    # les IndicateurHebdo liés à cette région, via la relation symétrique
    # définie plus bas sur IndicateurHebdo.region.
    indicateurs: Mapped[list["IndicateurHebdo"]] = relationship(back_populates="region")


class SemaineEpidemio(Base):
    __tablename__ = "semaine_epidemio"
    # Contrainte : impossible d'avoir deux fois la même (année, numéro de semaine ISO).
    __table_args__ = (UniqueConstraint("annee", "numero_semaine_iso", name="uq_semaine"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    annee: Mapped[int] = mapped_column(nullable=False)
    numero_semaine_iso: Mapped[int] = mapped_column(nullable=False)
    # Premier jour (lundi) et dernier jour (dimanche) de cette semaine ISO.
    date_debut: Mapped[dt.date] = mapped_column(Date, nullable=False)
    date_fin: Mapped[dt.date] = mapped_column(Date, nullable=False)

    # Idem Region.indicateurs : accès Python aux IndicateurHebdo de cette semaine.
    indicateurs: Mapped[list["IndicateurHebdo"]] = relationship(back_populates="semaine")

    @property
    def code(self) -> str:
        """Format ISO 'AAAA-SNN', identique au champ `semaine` de la source SPF ODISSÉ."""
        # Propriété calculée (pas stockée en base) : reformate année +
        # numéro de semaine en une chaîne unique lisible.
        return f"{self.annee}-S{self.numero_semaine_iso:02d}"


class IndicateurHebdo(Base):
    """Table pivot agrégée (C3) : incidence Sentinelles x urgences/SOS Médecins x météo x calendrier.

    Grain : une ligne par (région, semaine ISO). Alimentée par
    data_pipeline/aggregation/weekly_regional.py à partir des données brutes
    DuckDB. Servie par l'API GET /data (C5).
    """

    __tablename__ = "indicateur_hebdo"
    # Une seule ligne possible par (région, semaine) — sert de clé pour l'upsert.
    __table_args__ = (UniqueConstraint("region_id", "semaine_id", name="uq_indicateur_region_semaine"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Clés étrangères vers Region et SemaineEpidemio (jointure relationnelle).
    region_id: Mapped[int] = mapped_column(ForeignKey("region.id"), nullable=False)
    semaine_id: Mapped[int] = mapped_column(ForeignKey("semaine_epidemio.id"), nullable=False)

    # Réseau Sentinelles — incidence estimée pour 100 000 habitants
    # (nullable : certaines sources peuvent manquer pour une semaine donnée,
    # notamment la toute dernière semaine avant publication complète).
    incidence_grippe_sentinelles: Mapped[float | None] = mapped_column(Float)
    incidence_ira_sentinelles: Mapped[float | None] = mapped_column(Float)
    incidence_gastro_sentinelles: Mapped[float | None] = mapped_column(Float)

    # SPF ODISSÉ (ex-Géodes) — passages OSCOUR et actes SOS Médecins, taux pour 10 000 passages/actes
    taux_passages_urgences_grippe: Mapped[float | None] = mapped_column(Float)
    taux_actes_sos_medecins_grippe: Mapped[float | None] = mapped_column(Float)
    taux_passages_urgences_ira: Mapped[float | None] = mapped_column(Float)
    taux_actes_sos_medecins_ira: Mapped[float | None] = mapped_column(Float)
    taux_passages_urgences_gastro: Mapped[float | None] = mapped_column(Float)
    taux_actes_sos_medecins_gastro: Mapped[float | None] = mapped_column(Float)

    # Météo-France — moyenne hebdomadaire, régionale (moyenne des départements de la région)
    temperature_moyenne: Mapped[float | None] = mapped_column(Float)
    humidite_moyenne: Mapped[float | None] = mapped_column(Float)

    # Calendrier scolaire — proportion des académies de la région en vacances cette semaine-là
    part_academies_en_vacances: Mapped[float | None] = mapped_column(Float)

    # Horodatage d'ingestion, rempli automatiquement côté base (server_default
    # = calculé par PostgreSQL au moment de l'INSERT, pas par Python).
    ingere_le: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Accès Python à l'objet Region/SemaineEpidemio complet depuis une ligne
    # IndicateurHebdo (évite d'avoir à requêter séparément par region_id).
    region: Mapped["Region"] = relationship(back_populates="indicateurs")
    semaine: Mapped["SemaineEpidemio"] = relationship(back_populates="indicateurs")


class Prevision(Base):
    """Sorties du modèle prédictif (Brique 1, Phase 2). Table créée dès la Phase 1
    pour respecter le modèle de données défini en C15, mais non alimentée avant
    la Phase 2 (entraînement du modèle, C9/C13)."""

    __tablename__ = "prevision"
    # Une seule prévision par (région, semaine, version de modèle) — permet de
    # ré-exécuter une prévision (même version) sans dupliquer la ligne (upsert).
    __table_args__ = (UniqueConstraint("region_id", "semaine_id", "version_modele", name="uq_prevision"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    region_id: Mapped[int] = mapped_column(ForeignKey("region.id"), nullable=False)
    semaine_id: Mapped[int] = mapped_column(ForeignKey("semaine_epidemio.id"), nullable=False)
    # Valeur prévue par le modèle, jamais nulle (une prévision existe ou n'existe pas).
    incidence_grippe_prevue: Mapped[float] = mapped_column(Float, nullable=False)
    # Bornes de l'intervalle de confiance (peuvent être absentes si le modèle
    # n'a pas encore de métrique de RMSE en test pour les calculer).
    intervalle_confiance_bas: Mapped[float | None] = mapped_column(Float)
    intervalle_confiance_haut: Mapped[float | None] = mapped_column(Float)
    # Identifiant de la version du modèle qui a produit cette prévision
    # (traçabilité — voir model/model.py, registre de versions).
    version_modele: Mapped[str] = mapped_column(String(64), nullable=False)
    predit_le: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Accès Python direct à la région/semaine liées.
    region: Mapped["Region"] = relationship()
    semaine: Mapped["SemaineEpidemio"] = relationship()


# --- PostgreSQL : connexion (SQLAlchemy) ---

# Engine mis en cache au niveau module : un seul Engine (donc un seul pool de
# connexions) réutilisé pour tout le process, plutôt que d'en recréer un à
# chaque appel — PostgreSQL supporte très bien plusieurs connexions
# simultanées issues du même Engine (contrairement à DuckDB, voir plus bas).
_engine: Engine | None = None


def get_postgres_engine() -> Engine:
    """Crée l'Engine SQLAlchemy vers PostgreSQL au premier appel, puis
    retourne toujours le même (mise en cache via la variable globale `_engine`)."""
    global _engine
    if _engine is None:
        # `future=True` : active le style SQLAlchemy 2.0 (API stable, pas de
        # comportement legacy 1.x).
        _engine = create_engine(config.POSTGRES_URL, future=True)
    return _engine


def get_postgres_session() -> Session:
    """Ouvre une nouvelle Session (unité de travail ORM) sur l'Engine
    PostgreSQL partagé. Une Session par usage (ex: par requête HTTP côté
    API) — jamais partagée entre plusieurs threads/requêtes en parallèle."""
    return Session(get_postgres_engine())


def init_postgres_schema() -> None:
    """Crée les tables (si absentes) et amorce le référentiel des régions."""
    # Récupère (ou crée) l'Engine partagé.
    engine = get_postgres_engine()
    # Crée en base toutes les tables décrites par les modèles héritant de
    # `Base` ci-dessus (Region, SemaineEpidemio, IndicateurHebdo, Prevision) —
    # ne touche pas aux tables déjà existantes (idempotent).
    Base.metadata.create_all(engine)

    # Charge la liste de référence des 13 régions métropolitaines depuis le
    # fichier JSON versionné dans le repo.
    regions_ref = json.loads((config.REPO_ROOT / "data_pipeline" / "reference" / "regions.json").read_text(encoding="utf-8"))
    with get_postgres_session() as session:
        # Codes déjà présents en base, pour ne pas réinsérer une région existante.
        existing = {r.code_insee for r in session.query(Region).all()}
        added = 0
        for r in regions_ref["regions"]:
            if r["code_insee"] not in existing:
                # Crée l'objet Python et le marque pour insertion (pas encore
                # écrit en base tant que commit() n'a pas été appelé).
                session.add(Region(code_insee=r["code_insee"], nom=r["nom"]))
                added += 1
        # Écrit réellement toutes les insertions en attente dans la base,
        # en une seule transaction.
        session.commit()
    logger.info("Référentiel régions : %d région(s) ajoutée(s)", added)


# --- DuckDB : couche big data, tables quasi brutes par source (écriture ORM) ---
#
# Pas de cache d'engine au niveau module (contrairement à get_postgres_engine
# ci-dessus) : DuckDB n'autorise qu'une seule configuration de connexion
# active à la fois sur un même fichier, au sein d'un même process —
# duckdb_session() crée donc un engine dédié à chaque appel et le dispose()
# systématiquement en sortie, pour ne jamais entrer en conflit avec la
# connexion brute ouverte ensuite dans le même process pour l'agrégation
# (scripts/ingest_and_aggregate.py enchaîne ingestion SQLAlchemy puis lecture
# OLAP en connexion brute — vérifié : sans dispose(), la seconde échoue).


class BaseDuckDB(DeclarativeBase):
    """Classe de base séparée de `Base` (PostgreSQL) : DuckDB et PostgreSQL
    sont deux bases physiques différentes, donc deux "familles" de tables
    distinctes aux yeux de SQLAlchemy, même si toutes deux passent par l'ORM."""

    pass


# Séquence DuckDB nommée : génère des entiers croissants (1, 2, 3...) côté
# base, utilisée comme valeur par défaut de la clé primaire `id` ci-dessous
# (DuckDB ne supporte pas SERIAL/IDENTITY de la même façon que PostgreSQL).
_seq_raw_sentinelles = Sequence("raw_sentinelles_id_seq")


class RawSentinelles(BaseDuckDB):
    """Données quasi brutes du Réseau Sentinelles (une ligne par indicateur x
    semaine x région), écrites par data_pipeline/ingestion/sentinelles.py."""

    __tablename__ = "raw_sentinelles"

    # `server_default=..._id_seq.next_value()` : c'est DuckDB (pas Python) qui
    # calcule la valeur de `id` à l'insertion, via la séquence ci-dessus.
    id: Mapped[int] = mapped_column(Integer, _seq_raw_sentinelles, primary_key=True, server_default=_seq_raw_sentinelles.next_value())
    # 3 (grippe), 25 (ira) ou 6 (gastro) — code indicateur Sentiweb.
    indicateur_code: Mapped[int | None] = mapped_column()
    # Libellé interne correspondant ('grippe' | 'ira' | 'gastro').
    indicateur_libelle: Mapped[str | None] = mapped_column()
    semaine: Mapped[int | None] = mapped_column()  # format AAAASS (ex: 202502)
    region_code_insee: Mapped[str | None] = mapped_column()
    region_nom: Mapped[str | None] = mapped_column()
    # Incidence brute (nombre de cas estimés) et son intervalle de confiance.
    incidence: Mapped[float | None] = mapped_column(Float)
    incidence_bas: Mapped[float | None] = mapped_column(Float)
    incidence_haut: Mapped[float | None] = mapped_column(Float)
    # Même incidence, ramenée à 100 000 habitants (comparable entre régions).
    incidence_100k: Mapped[float | None] = mapped_column(Float)
    incidence_100k_bas: Mapped[float | None] = mapped_column(Float)
    incidence_100k_haut: Mapped[float | None] = mapped_column(Float)
    # Date/heure à laquelle cette ligne a été ingérée (traçabilité).
    ingere_le: Mapped[dt.datetime | None] = mapped_column(DateTime)


_seq_raw_urgences_spf = Sequence("raw_urgences_spf_id_seq")


class RawUrgencesSpf(BaseDuckDB):
    """Données quasi brutes SPF ODISSÉ — passages aux urgences (OSCOUR) et
    actes SOS Médecins, écrites par data_pipeline/ingestion/urgences_spf.py."""

    __tablename__ = "raw_urgences_spf"

    id: Mapped[int] = mapped_column(Integer, _seq_raw_urgences_spf, primary_key=True, server_default=_seq_raw_urgences_spf.next_value())
    pathologie: Mapped[str | None] = mapped_column()  # 'grippe' | 'ira' | 'gastro'
    semaine: Mapped[str | None] = mapped_column()  # format ISO 'AAAA-Snn'
    date_complet: Mapped[dt.date | None] = mapped_column(Date)
    region_code_insee: Mapped[str | None] = mapped_column()
    region_nom: Mapped[str | None] = mapped_column()
    # Tranche d'âge concernée par la ligne (toujours "Tous âges" ici, filtré
    # à l'ingestion pour rester au même grain que Sentinelles).
    tranche_age: Mapped[str | None] = mapped_column()
    # Taux pour 10 000 passages/actes, un par canal de suivi.
    taux_passages_urgences: Mapped[float | None] = mapped_column(Float)
    taux_hospit_urgences: Mapped[float | None] = mapped_column(Float)
    taux_actes_sos_medecins: Mapped[float | None] = mapped_column(Float)
    ingere_le: Mapped[dt.datetime | None] = mapped_column(DateTime)


_seq_raw_meteo = Sequence("raw_meteo_id_seq")


class RawMeteo(BaseDuckDB):
    """Données climatologiques quotidiennes brutes (une ligne par station
    météo x jour), écrites par data_pipeline/ingestion/meteo_france.py."""

    __tablename__ = "raw_meteo"

    id: Mapped[int] = mapped_column(Integer, _seq_raw_meteo, primary_key=True, server_default=_seq_raw_meteo.next_value())
    departement_code: Mapped[str | None] = mapped_column()
    region_code_insee: Mapped[str | None] = mapped_column()
    # Identifiant de la station météo physique.
    num_poste: Mapped[str | None] = mapped_column()
    date: Mapped[dt.date | None] = mapped_column(Date)
    temperature_moyenne: Mapped[float | None] = mapped_column(Float)  # TM, °C
    humidite_moyenne: Mapped[float | None] = mapped_column(Float)  # UM, %
    ingere_le: Mapped[dt.datetime | None] = mapped_column(DateTime)


_seq_raw_calendrier_scolaire = Sequence("raw_calendrier_scolaire_id_seq")


class RawCalendrierScolaire(BaseDuckDB):
    """Périodes de vacances scolaires par académie (grain académie, pas
    région — voir docstring du module), écrites par
    data_pipeline/ingestion/calendrier_scolaire.py."""

    __tablename__ = "raw_calendrier_scolaire"

    id: Mapped[int] = mapped_column(
        Integer, _seq_raw_calendrier_scolaire, primary_key=True, server_default=_seq_raw_calendrier_scolaire.next_value()
    )
    academie: Mapped[str | None] = mapped_column()
    region_code_insee: Mapped[str | None] = mapped_column()
    # Zone de vacances (A, B ou C).
    zone: Mapped[str | None] = mapped_column()
    # Année scolaire concernée (ex: "2025-2026").
    annee_scolaire: Mapped[str | None] = mapped_column()
    # Libellé de la période (ex: "Vacances de Noël").
    description: Mapped[str | None] = mapped_column()
    date_debut: Mapped[dt.date | None] = mapped_column(Date)
    date_fin: Mapped[dt.date | None] = mapped_column(Date)
    ingere_le: Mapped[dt.datetime | None] = mapped_column(DateTime)


def get_duckdb_engine(read_only: bool = False) -> Engine:
    """Engine SQLAlchemy dédié (voir note ci-dessus) — à dispose() par l'appelant, jamais mis en cache."""
    # En lecture seule (agrégation, requêtes ad hoc), on le précise à DuckDB
    # via connect_args pour autoriser plusieurs lecteurs simultanés sans
    # bloquer une éventuelle écriture en cours ailleurs.
    connect_args = {"read_only": True} if read_only else {}
    return create_engine(f"duckdb:///{config.DUCKDB_PATH}", connect_args=connect_args)


@contextmanager
def duckdb_session():
    """Session ORM SQLAlchemy sur DuckDB pour l'écriture (ingestion, C1). Ferme
    la session ET dispose l'engine en sortie, y compris si l'appelant laisse
    remonter une exception (cf. tolérance aux pannes de data_pipeline/ingestion,
    qui capture ensuite l'erreur pour construire un IngestionResult en échec)."""
    # Un engine/une session tout neufs, dédiés à cet appel.
    engine = get_duckdb_engine()
    session = Session(engine)
    try:
        # Rend la main à l'appelant (bloc `with duckdb_session() as session:`)
        # avec la session prête à l'emploi.
        yield session
    finally:
        # Exécuté systématiquement en sortie du `with`, même en cas
        # d'exception : referme la session ORM puis libère la connexion
        # DuckDB sous-jacente (dispose), pour qu'une autre connexion (ex:
        # lecture OLAP juste après) puisse s'ouvrir sans conflit.
        session.close()
        engine.dispose()


@contextmanager
def duckdb_connection(read_only: bool = False):
    """Connexion SQLAlchemy brute sur DuckDB pour la lecture (agrégation C3,
    requêtes ad hoc C2, data_pipeline/queries/run_query.py) : SQL direct +
    pandas.read_sql, sans passer par les modèles ORM RawXxx — un usage OLAP
    en lecture seule qui n'a pas besoin d'objets, mais qui reste sur le même
    engine SQLAlchemy que l'écriture plutôt que sur le module `duckdb`
    importé directement. Ferme la connexion ET dispose l'engine en sortie,
    même logique que duckdb_session()."""
    engine = get_duckdb_engine(read_only=read_only)
    # Connexion SQLAlchemy "bas niveau" (pas de Session ORM) : exécute du SQL
    # arbitraire et retourne des lignes brutes, exploitables par pandas.read_sql.
    connection = engine.connect()
    try:
        yield connection
    finally:
        connection.close()
        engine.dispose()


def init_duckdb_schema() -> None:
    """Crée (si absentes) les 4 tables brutes DuckDB décrites par les modèles
    RawXxx ci-dessus."""
    engine = get_duckdb_engine()
    try:
        BaseDuckDB.metadata.create_all(engine)
    finally:
        engine.dispose()
    logger.info("Schéma DuckDB (tables brutes) prêt")
