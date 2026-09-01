"""Pluggable görünüm skorlama motorları — bkz. scorers.py.

Deney amaçlı: birden çok yöntem paralel çalıştırılıp evaluation.py ile
walk-forward doğruluk üzerinde karşılaştırılır. Kazanan, stock_stance'in
varsayılan motoru olur (STANCE_SCORER).
"""

from app.analysis.scoring.base import ScoreResult, ScoreThresholds
from app.analysis.scoring.features import Features, compute_features
from app.analysis.scoring.scorers import ALL_SCORERS, get_scorer

__all__ = [
    "ScoreResult",
    "ScoreThresholds",
    "Features",
    "compute_features",
    "ALL_SCORERS",
    "get_scorer",
]
