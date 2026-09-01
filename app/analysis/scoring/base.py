"""Scorer arayüzü — bir özellik vektöründen deterministik bir görünüm skoru üretir.

Skor tek bir sürekli sayıdır (yaklaşık -1 … +1 aralığında, ama sınırlanmaz):
  > +THRESHOLD_STRONG   -> AL (güçlü)
  > +THRESHOLD          -> AL
  -THRESHOLD .. +THRESHOLD -> TUT
  < -THRESHOLD          -> SAT
  < -THRESHOLD_STRONG   -> SAT (güçlü)

Eşikler her scorer'a özel olabilir (`thresholds`). `reasons`/`counter_points`
serbest metindir ve emir kipi KULLANMAZ (PLAN.md ilkesi) — yalnızca gözlem.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.analysis.macro_regime import MacroRegime
from app.analysis.scoring.features import Features


@dataclass(slots=True)
class ScoreThresholds:
    weak: float = 0.15
    strong: float = 0.5


@dataclass(slots=True)
class ScoreResult:
    score: float
    action_label: str          # AL | TUT | SAT
    action_strength: str       # guclu | normal
    outlook: str               # guclu_yukari | yukari | notr | asagi | guclu_asagi | yetersiz_veri
    reasons: list[str] = field(default_factory=list)
    counter_points: list[str] = field(default_factory=list)
    components: dict[str, float] = field(default_factory=dict)  # şeffaflık/hata ayıklama


_OUTLOOK_ORDER = ["guclu_asagi", "asagi", "notr", "yukari", "guclu_yukari"]


def result_from_score(
    score: float,
    thresholds: ScoreThresholds,
    reasons: list[str],
    counter_points: list[str],
    components: dict[str, float] | None = None,
    *,
    insufficient: bool = False,
) -> ScoreResult:
    if insufficient:
        return ScoreResult(
            score=0.0,
            action_label="TUT",
            action_strength="normal",
            outlook="yetersiz_veri",
            reasons=reasons or ["Yeterli fiyat geçmişi yok."],
            counter_points=counter_points,
            components=components or {},
        )
    if score >= thresholds.strong:
        outlook, action, strength = "guclu_yukari", "AL", "guclu"
    elif score >= thresholds.weak:
        outlook, action, strength = "yukari", "AL", "normal"
    elif score <= -thresholds.strong:
        outlook, action, strength = "guclu_asagi", "SAT", "guclu"
    elif score <= -thresholds.weak:
        outlook, action, strength = "asagi", "SAT", "normal"
    else:
        outlook, action, strength = "notr", "TUT", "normal"
    return ScoreResult(
        score=round(score, 4),
        action_label=action,
        action_strength=strength,
        outlook=outlook,
        reasons=reasons,
        counter_points=counter_points,
        components=components or {},
    )


class Scorer(Protocol):
    name: str
    thresholds: ScoreThresholds

    def score(self, features: Features, regime: MacroRegime | None, asset_class: str) -> ScoreResult: ...
