"""Walk-forward doğruluk değerlendirmesi — hangi scorer geçmişte daha isabetli?

Yöntem (look-ahead'siz):
  Her enstrüman ve her scorer için, geçmişteki her işlem gününde (yeterli
  ısınma verisi biriktikten sonra) O GÜNE KADARKİ veriyle bir görünüm skoru
  üret. Sonra o günden `horizon` gün sonraki gerçek % getiriye bak.

  - AL günleri: forward getiri > 0 ise "isabet"
  - SAT günleri: forward getiri < 0 ise "isabet"
  - TUT günleri: yön iddiası yok — isabet hesabına girmez ama "sinyal yok"
    fırsat maliyeti ayrı raporlanır.

Metrikler (scorer başına, tüm enstrüman + tüm gün birleşik):
  directional_accuracy : AL/SAT sinyallerinin doğru yönü tutturma oranı (%)
  avg_signal_return    : sinyal yönüne göre işaretli ortalama forward getiri
                         (AL için +ret, SAT için -ret) — winsorize edilmiş
  return_per_signal_vol : avg_signal_return / getiri std (Sharpe-benzeri, tek ufuk)
  coverage             : AL+SAT günlerinin tüm günlere oranı (çok düşükse motor pasif)
  vs_buy_hold          : avg_signal_return - (dönem boyu ortalama forward getiri)
  n_signals            : değerlendirilen AL/SAT sinyal sayısı
  strong_accuracy      : yalnızca "güçlü" (guclu_*) sinyallerin isabeti

Ayrıca in-sample / out-of-sample ayrımı: verinin ilk %60'ı IS, son %40'ı OOS —
OOS metrikleri overfitting'e karşı asıl ölçüttür.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
from sqlmodel import Session, select

from app.analysis.macro_regime import MacroRegime, compute_macro_regime
from app.analysis.price_series import load_daily_prices, winsorize_returns
from app.analysis.scoring.features import compute_features
from app.analysis.scoring.scorers import ALL_SCORERS
from app.models import AssetClass, Instrument

WARMUP_DAYS = 60          # bu kadar gün birikmeden skor üretilmez
DEFAULT_HORIZONS = (5, 10, 20)
EVAL_ASSET_CLASSES = {AssetClass.BIST, AssetClass.GLOBAL_EQUITY}
OOS_FRACTION = 0.4        # son %40 out-of-sample
STEP = 2                  # her 2 günde bir değerlendir (örnekler zaten yüksek korelasyonlu)
CV_FOLDS = 4              # zaman-serisi k-fold: son 4 bloğun her biri sırayla OOS


@dataclass(slots=True)
class Metrics:
    n_signals: int = 0
    n_al: int = 0
    n_sat: int = 0
    n_tut: int = 0
    directional_accuracy: float | None = None
    strong_accuracy: float | None = None
    avg_signal_return: float | None = None
    return_per_signal_vol: float | None = None
    coverage: float | None = None
    vs_buy_hold: float | None = None


@dataclass(slots=True)
class ScorerHorizonReport:
    scorer: str
    horizon: int
    overall: Metrics
    in_sample: Metrics
    out_of_sample: Metrics
    cv_accuracy_mean: float | None = None   # zaman-serisi k-fold ortalama isabet
    cv_accuracy_std: float | None = None    # foldlar arası dağılım (düşük = tutarlı)


@dataclass(slots=True)
class EvaluationReport:
    horizons: list[int]
    instruments_evaluated: list[str]
    total_days_scored: int
    by_scorer: list[ScorerHorizonReport] = field(default_factory=list)
    ranking: list[dict] = field(default_factory=list)  # OOS'e göre sıralı özet
    notes: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
def _forward_return(close: pd.Series, idx: int, horizon: int) -> float | None:
    tgt = idx + horizon
    if tgt >= len(close):
        return None
    a, b = close.iloc[idx], close.iloc[tgt]
    if not a:
        return None
    return (b - a) / a * 100


@dataclass(slots=True)
class _Sample:
    action: str          # AL | SAT | TUT
    strong: bool
    fwd_ret: float
    is_oos: bool
    fold: int            # hangi zaman bloğu (0..CV_FOLDS-1)


def _precompute_features(df: pd.DataFrame, horizon: int) -> list[tuple[int, object, float]]:
    """(idx, Features, forward_return) — scorer'dan bağımsız, bir kez hesaplanır."""
    close = df["close"].reset_index(drop=True)
    n = len(close)
    if n < WARMUP_DAYS + horizon + 5:
        return []
    out = []
    for idx in range(WARMUP_DAYS, n - horizon, STEP):
        fwd = _forward_return(close, idx, horizon)
        if fwd is None:
            continue
        out.append((idx, compute_features(df, as_of_idx=idx), fwd))
    return out


def _score_precomputed(
    precomp: list[tuple[int, object, float]],
    n_total: int,
    scorer,
    regime: MacroRegime,
    asset_class: str,
) -> tuple[list[_Sample], list[float]]:
    oos_start = int(n_total * (1 - OOS_FRACTION))
    fold_size = max((n_total - WARMUP_DAYS) // CV_FOLDS, 1)
    samples: list[_Sample] = []
    all_fwd: list[float] = []
    for idx, feats, fwd in precomp:
        all_fwd.append(fwd)
        res = scorer.score(feats, regime, asset_class)
        if res.outlook == "yetersiz_veri":
            continue
        fold = min((idx - WARMUP_DAYS) // fold_size, CV_FOLDS - 1)
        samples.append(
            _Sample(
                action=res.action_label,
                strong=res.action_strength == "guclu",
                fwd_ret=fwd,
                is_oos=idx >= oos_start,
                fold=fold,
            )
        )
    return samples, all_fwd


def _metrics(samples: list[_Sample], all_fwd: list[float], total_days: int) -> Metrics:
    m = Metrics()
    if not samples:
        return m
    m.n_al = sum(1 for s in samples if s.action == "AL")
    m.n_sat = sum(1 for s in samples if s.action == "SAT")
    m.n_tut = sum(1 for s in samples if s.action == "TUT")
    directional = [s for s in samples if s.action in ("AL", "SAT")]
    m.n_signals = len(directional)
    if total_days:
        m.coverage = round(len(directional) / total_days * 100, 1)

    if directional:
        hits = sum(
            1
            for s in directional
            if (s.action == "AL" and s.fwd_ret > 0) or (s.action == "SAT" and s.fwd_ret < 0)
        )
        m.directional_accuracy = round(hits / len(directional) * 100, 1)

        signed = pd.Series(
            [s.fwd_ret if s.action == "AL" else -s.fwd_ret for s in directional]
        )
        signed_w = winsorize_returns(signed)
        m.avg_signal_return = round(float(signed_w.mean()), 3)
        vol = float(signed_w.std())
        if vol > 1e-9:
            m.return_per_signal_vol = round(m.avg_signal_return / vol, 3)

        if all_fwd:
            m.vs_buy_hold = round(m.avg_signal_return - float(pd.Series(all_fwd).mean()), 3)

        strong = [s for s in directional if s.strong]
        if len(strong) >= 5:
            sh = sum(
                1
                for s in strong
                if (s.action == "AL" and s.fwd_ret > 0) or (s.action == "SAT" and s.fwd_ret < 0)
            )
            m.strong_accuracy = round(sh / len(strong) * 100, 1)
    return m


def run_evaluation(
    session: Session,
    horizons: tuple[int, ...] = DEFAULT_HORIZONS,
    scorer_names: list[str] | None = None,
) -> EvaluationReport:
    scorers = {k: v for k, v in ALL_SCORERS.items() if not scorer_names or k in scorer_names}
    regime = compute_macro_regime(session)

    instruments = session.exec(
        select(Instrument).where(Instrument.active == True)  # noqa: E712
    ).all()
    instruments = [i for i in instruments if i.asset_class in EVAL_ASSET_CLASSES]

    # Fiyat serilerini bir kez yükle
    series: dict[int, pd.DataFrame] = {}
    for inst in instruments:
        df = load_daily_prices(session, inst.id)
        if len(df) >= WARMUP_DAYS + max(horizons) + 5:
            series[inst.id] = df

    evaluated = [i.symbol for i in instruments if i.id in series]
    report = EvaluationReport(
        horizons=list(horizons),
        instruments_evaluated=evaluated,
        total_days_scored=0,
    )
    if not series:
        report.notes.append(
            "Değerlendirilebilecek yeterli fiyat geçmişi olan hisse/endeks yok "
            f"(en az {WARMUP_DAYS + max(horizons) + 5} gün gerekir). Panelden 'Şimdi Veri Çek'."
        )
        return report

    total_days = 0
    for h in horizons:
        # Özellikleri scorer'lardan bağımsız, enstrüman başına BİR KEZ hesapla
        precomp: dict[int, tuple[list, int]] = {}
        for inst in instruments:
            df = series.get(inst.id)
            if df is None:
                continue
            precomp[inst.id] = (_precompute_features(df, h), len(df))

        if h == horizons[0]:
            total_days = sum(len(p) for p, _ in precomp.values())

        for sname, scorer in scorers.items():
            all_samples: list[_Sample] = []
            all_fwd: list[float] = []
            for inst in instruments:
                pc = precomp.get(inst.id)
                if pc is None:
                    continue
                samples, fwd = _score_precomputed(pc[0], pc[1], scorer, regime, inst.asset_class)
                all_samples.extend(samples)
                all_fwd.extend(fwd)

            is_samples = [s for s in all_samples if not s.is_oos]
            oos_samples = [s for s in all_samples if s.is_oos]

            # Zaman-serisi k-fold: her fold'u ayrı OOS gibi ölç, isabet dağılımını al
            fold_accs = []
            for k in range(CV_FOLDS):
                fk = [s for s in all_samples if s.fold == k and s.action in ("AL", "SAT")]
                if len(fk) >= 10:
                    hits = sum(
                        1
                        for s in fk
                        if (s.action == "AL" and s.fwd_ret > 0) or (s.action == "SAT" and s.fwd_ret < 0)
                    )
                    fold_accs.append(hits / len(fk) * 100)
            cv_mean = round(sum(fold_accs) / len(fold_accs), 1) if fold_accs else None
            cv_std = (
                round((sum((a - cv_mean) ** 2 for a in fold_accs) / len(fold_accs)) ** 0.5, 1)
                if fold_accs and len(fold_accs) >= 2
                else None
            )

            report.by_scorer.append(
                ScorerHorizonReport(
                    scorer=sname,
                    horizon=h,
                    overall=_metrics(all_samples, all_fwd, len(all_fwd)),
                    in_sample=_metrics(is_samples, all_fwd, len(all_fwd)),
                    out_of_sample=_metrics(oos_samples, all_fwd, len(all_fwd)),
                    cv_accuracy_mean=cv_mean,
                    cv_accuracy_std=cv_std,
                )
            )
    report.total_days_scored = total_days

    # Sıralama: OOS isabet + k-fold ortalama isabet + return/vol; foldlar arası
    # yüksek std (tutarsızlık) ceza.
    ref_h = horizons[len(horizons) // 2]  # orta ufuk
    rows = []
    for r in report.by_scorer:
        if r.horizon != ref_h:
            continue
        oos = r.out_of_sample
        acc = oos.directional_accuracy or 0
        cv = r.cv_accuracy_mean or acc
        rpv = oos.return_per_signal_vol or 0
        consistency_penalty = (r.cv_accuracy_std or 0) / 100
        rank_score = (
            (acc - 50) / 50 * 0.4
            + (cv - 50) / 50 * 0.4
            + rpv * 0.2
            - consistency_penalty
        )
        rows.append(
            {
                "scorer": r.scorer,
                "horizon": ref_h,
                "oos_accuracy": oos.directional_accuracy,
                "cv_accuracy_mean": r.cv_accuracy_mean,
                "cv_accuracy_std": r.cv_accuracy_std,
                "oos_avg_return": oos.avg_signal_return,
                "oos_return_per_vol": oos.return_per_signal_vol,
                "oos_vs_buy_hold": oos.vs_buy_hold,
                "oos_coverage": oos.coverage,
                "oos_n_signals": oos.n_signals,
                "oos_strong_accuracy": oos.strong_accuracy,
                "rank_score": round(rank_score, 3),
            }
        )
    rows.sort(key=lambda x: x["rank_score"], reverse=True)
    report.ranking = rows

    if total_days < 200:
        report.notes.append(
            f"Yalnızca {total_days} gün-örnek değerlendirildi — sonuçlar istatistiksel olarak "
            "zayıf. Daha fazla geçmiş veri biriktikçe güvenilirlik artar."
        )
    return report
