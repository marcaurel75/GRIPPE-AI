"""Métriques d'évaluation (C12) et comparaison à une base de référence naïve.

Le MAPE (Mean Absolute Percentage Error) est indéfini quand la valeur
réelle vaut 0 (incidence nulle certaines semaines creuses). Ces lignes sont
exclues du calcul du MAPE (mais pas du RMSE/MAE) — leur nombre est toujours
rapporté pour rester transparent sur la couverture réelle de la métrique.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def rmse(y_true: pd.Series, y_pred: pd.Series) -> float:
    return float(np.sqrt(np.mean((np.asarray(y_true) - np.asarray(y_pred)) ** 2)))


def mae(y_true: pd.Series, y_pred: pd.Series) -> float:
    return float(np.mean(np.abs(np.asarray(y_true) - np.asarray(y_pred))))


def mape(y_true: pd.Series, y_pred: pd.Series) -> tuple[float, int]:
    """Retourne (MAPE en %, nombre de lignes exclues car y_true == 0)."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mask = y_true != 0
    exclues = int((~mask).sum())
    if mask.sum() == 0:
        return float("nan"), exclues
    valeur = float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100)
    return valeur, exclues


def predictions_baseline_persistance(df: pd.DataFrame) -> pd.Series:
    """Base de référence naïve : prévoir S+1 = valeur observée en S. Un
    modèle entraîné qui ne bat pas cette base de référence n'apporte aucune
    valeur ajoutée (cf. test de non-régression, model/tests/test_train_thresholds.py)."""
    return df["incidence_grippe_S"]


def calculer_metriques(y_true: pd.Series, y_pred: pd.Series) -> dict:
    valeur_mape, exclues_mape = mape(y_true, y_pred)
    return {
        "rmse": rmse(y_true, y_pred),
        "mae": mae(y_true, y_pred),
        "mape_pct": valeur_mape,
        "mape_lignes_exclues_cible_nulle": exclues_mape,
        "n": len(y_true),
    }
