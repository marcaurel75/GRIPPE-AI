"""Schéma PostgreSQL (C4) — modèles SQLAlchemy.

Ce schéma affine le modèle conceptuel de docs/modele-donnees.md sur un point :
la donnée de calendrier scolaire n'est pas stockée comme un simple booléen
"vacances oui/non" par région, car les zones A/B/C sont définies par académie,
et une région peut contenir plusieurs académies (parfois dans des zones
différentes — ex. Nouvelle-Aquitaine = académies de Bordeaux, Limoges,
Poitiers). `CALENDRIER_SCOLAIRE` reste donc au grain académie ; l'agrégation
hebdo/région (C3) calcule une proportion `part_academies_en_vacances`
(0 à 1) plutôt qu'un booléen, pour ne pas fabriquer une fausse précision.

Toutes les données sont agrégées (hebdomadaire x région ou académie) —
aucune donnée individuelle, aucune donnée de santé nominative.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Date, DateTime, Float, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Region(Base):
    __tablename__ = "region"

    id: Mapped[int] = mapped_column(primary_key=True)
    code_insee: Mapped[str] = mapped_column(String(2), unique=True, nullable=False)
    nom: Mapped[str] = mapped_column(String(64), nullable=False)

    indicateurs: Mapped[list["IndicateurHebdo"]] = relationship(back_populates="region")


class SemaineEpidemio(Base):
    __tablename__ = "semaine_epidemio"
    __table_args__ = (UniqueConstraint("annee", "numero_semaine_iso", name="uq_semaine"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    annee: Mapped[int] = mapped_column(nullable=False)
    numero_semaine_iso: Mapped[int] = mapped_column(nullable=False)
    date_debut: Mapped[dt.date] = mapped_column(Date, nullable=False)
    date_fin: Mapped[dt.date] = mapped_column(Date, nullable=False)

    indicateurs: Mapped[list["IndicateurHebdo"]] = relationship(back_populates="semaine")

    @property
    def code(self) -> str:
        """Format ISO 'AAAA-SNN', identique au champ `semaine` de la source SPF ODISSÉ."""
        return f"{self.annee}-S{self.numero_semaine_iso:02d}"


class IndicateurHebdo(Base):
    """Table pivot agrégée (C3) : incidence Sentinelles x urgences/SOS Médecins x météo x calendrier.

    Grain : une ligne par (région, semaine ISO). Alimentée par
    data_pipeline/aggregation/weekly_regional.py à partir des données brutes
    DuckDB. Servie par l'API GET /data (C5).
    """

    __tablename__ = "indicateur_hebdo"
    __table_args__ = (UniqueConstraint("region_id", "semaine_id", name="uq_indicateur_region_semaine"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    region_id: Mapped[int] = mapped_column(ForeignKey("region.id"), nullable=False)
    semaine_id: Mapped[int] = mapped_column(ForeignKey("semaine_epidemio.id"), nullable=False)

    # Réseau Sentinelles — incidence estimée pour 100 000 habitants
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

    ingere_le: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    region: Mapped["Region"] = relationship(back_populates="indicateurs")
    semaine: Mapped["SemaineEpidemio"] = relationship(back_populates="indicateurs")


class Prevision(Base):
    """Sorties du modèle prédictif (Brique 1, Phase 2). Table créée dès la Phase 1
    pour respecter le modèle de données défini en C15, mais non alimentée avant
    la Phase 2 (entraînement du modèle, C9/C13)."""

    __tablename__ = "prevision"
    __table_args__ = (UniqueConstraint("region_id", "semaine_id", "version_modele", name="uq_prevision"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    region_id: Mapped[int] = mapped_column(ForeignKey("region.id"), nullable=False)
    semaine_id: Mapped[int] = mapped_column(ForeignKey("semaine_epidemio.id"), nullable=False)
    incidence_grippe_prevue: Mapped[float] = mapped_column(Float, nullable=False)
    intervalle_confiance_bas: Mapped[float | None] = mapped_column(Float)
    intervalle_confiance_haut: Mapped[float | None] = mapped_column(Float)
    version_modele: Mapped[str] = mapped_column(String(64), nullable=False)
    predit_le: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    region: Mapped["Region"] = relationship()
    semaine: Mapped["SemaineEpidemio"] = relationship()
