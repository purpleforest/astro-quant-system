"""Periodic Review & Self-Learning Engine (Weekly / Monthly / Yearly).

Reconciles historical prediction snapshots in ./memory/predictions/ against real OHLCV,
computes turning-point hit rate (±1 trading day, >1.5x ATR or local pivot),
direction accuracy, volatility correlation, and per-factor win rate, then updates
./memory/weights.json (lr=0.05, bounds [0.1, 2.5], normalized), extracts rules to
./memory/learned_rules.json, and logs full audit records to ./memory/review_log.jsonl.
"""

from __future__ import annotations

import copy
import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import numpy as np

from config.assets import ASSETS, FACTOR_KEYS, FACTOR_LABELS_ZH
from src.eastern_calendar import collect_eastern_series
from src.market_data import is_us_trading_day
from src.memory_store import MemoryStore, WEIGHT_MAX, WEIGHT_MIN
from src.scoring_engine import build_forecast_snapshot
from src.western_ephemeris import collect_western_series


def _review_window(review_type: str, as_of: date) -> Tuple[date, date]:
    if review_type == "weekly":
        # Monday..as_of (or last 7 days)
        start = as_of - timedelta(days=as_of.weekday())
        if (as_of - start).days < 3:
            start = as_of - timedelta(days=6)
        return start, as_of
    if review_type == "monthly":
        start = date(as_of.year, as_of.month, 1)
        return start, as_of
    if review_type == "yearly":
        start = date(as_of.year, 1, 1)
        return start, as_of
    raise ValueError(f"Unsupported review_type: {review_type}")


def _compute_realized_series(history: Dict[str, Dict[str, float]], start_d: date, end_d: date) -> List[Dict[str, Any]]:
    """Compute actual daily returns, true range / ATR(14) ratio, and local pivot flags."""
    all_dates = sorted(history.keys())
    if len(all_dates) < 20:
        return []

    # Compute rolling ATR(14) across full history
    tr_map: Dict[str, float] = {}
    atr_map: Dict[str, float] = {}
    ret_map: Dict[str, float] = {}
    tr_window: List[float] = []

    for i, d_str in enumerate(all_dates):
        bar = history[d_str]
        h, l, c = bar["high"], bar["low"], bar["close"]
        if i == 0:
            tr = abs(h - l)
            ret = 0.0
        else:
            pc = history[all_dates[i - 1]]["close"]
            tr = max(abs(h - l), abs(h - pc), abs(l - pc))
            ret = ((c / pc) - 1.0) if pc > 0 else 0.0
        tr_map[d_str] = tr
        ret_map[d_str] = ret
        tr_window.append(tr)
        if len(tr_window) > 14:
            tr_window.pop(0)
        # Use prior 14-day ATR so today's spike doesn't dilute its own denominator
        if i >= 1:
            prev_atr = sum(tr_window[:-1]) / max(1, len(tr_window) - 1) if len(tr_window) > 1 else tr
            atr_map[d_str] = max(prev_atr, 1e-8)
        else:
            atr_map[d_str] = max(tr, 1e-8)

    # Identify 3-bar local price extremes (pivot highs / pivot lows)
    pivot_set = set()
    for i in range(1, len(all_dates) - 1):
        d_str = all_dates[i]
        h_cur, l_cur = history[d_str]["high"], history[d_str]["low"]
        h_prev, l_prev = history[all_dates[i - 1]]["high"], history[all_dates[i - 1]]["low"]
        h_next, l_next = history[all_dates[i + 1]]["high"], history[all_dates[i + 1]]["low"]
        if (h_cur >= h_prev and h_cur >= h_next) or (l_cur <= l_prev and l_cur <= l_next):
            pivot_set.add(d_str)

    s_str, e_str = start_d.isoformat(), end_d.isoformat()
    out: List[Dict[str, Any]] = []
    for d_str in all_dates:
        if s_str <= d_str <= e_str:
            bar = history[d_str]
            atr_ratio = tr_map[d_str] / atr_map[d_str]
            out.append({
                "date": d_str,
                "open": bar["open"],
                "high": bar["high"],
                "low": bar["low"],
                "close": bar["close"],
                "ret_pct": round(ret_map[d_str] * 100.0, 3),
                "atr_ratio": round(atr_ratio, 3),
                "is_vol_spike": atr_ratio >= 1.5,
                "is_pivot": d_str in pivot_set,
                "is_turning_event": (atr_ratio >= 1.5) or (d_str in pivot_set and atr_ratio >= 1.15),
            })
    return out


def _collect_daily_predictions_for_window(
    store: MemoryStore,
    review_type: str,
    start_d: date,
    end_d: date,
    market_data: Dict[str, Any],
    weights_doc: Dict[str, Any],
    rules_doc: Dict[str, Any],
    ref_tz: ZoneInfo,
) -> Tuple[Dict[str, Dict[str, Dict[str, Any]]], str]:
    """Gather archived prediction snapshots for [start_d, end_d].

    Returns (per_asset_date_preds, mode_label) where mode_label is 'live_snapshots'
    when archived snapshots cover the window, or 'walkforward_backfill' when supplementing
    missing early days on an initial system run (using genuine historical ephemeris &
    pre-update weights, never fabricated values).
    """
    period_types = ["daily", "weekly"] if review_type == "weekly" else ["weekly", "monthly", "daily"]
    snapshots = store.load_predictions(
        period_types=period_types,
        start_ymd=(start_d - timedelta(days=7)).strftime("%Y%m%d"),
        end_ymd=end_d.strftime("%Y%m%d"),
    )

    per_asset_preds: Dict[str, Dict[str, Dict[str, Any]]] = {a.symbol: {} for a in ASSETS}
    # Prefer daily snapshots over weekly/monthly snapshots when overlapping on same date
    priority = {"yearly": 0, "monthly": 1, "weekly": 2, "daily": 3}
    snapshots.sort(key=lambda s: (priority.get(s.get("period_type", "daily"), 0), s.get("generated_utc", "")))

    s_str, e_str = start_d.isoformat(), end_d.isoformat()
    for snap in snapshots:
        for asset_rec in snap.get("assets", []):
            sym = asset_rec["symbol"]
            if sym not in per_asset_preds:
                continue
            for day_rec in asset_rec.get("daily_series", []):
                d = day_rec["date"]
                if s_str <= d <= e_str:
                    per_asset_preds[sym][d] = day_rec

    # Check live snapshot coverage against trading days in the window
    window_dates: List[date] = []
    cur = start_d
    while cur <= end_d:
        window_dates.append(cur)
        cur += timedelta(days=1)

    sample_sym = ASSETS[0].symbol
    covered_live = len(per_asset_preds[sample_sym])
    trading_days_count = sum(1 for d in window_dates if is_us_trading_day(d))

    if covered_live >= max(2, int(0.6 * trading_days_count)):
        return per_asset_preds, "live_snapshots"

    # Supplement missing dates via genuine historical walk-forward calculation (no lookahead)
    missing_dates = [d for d in window_dates if d.isoformat() not in per_asset_preds[sample_sym]]
    if missing_dates:
        east_s = collect_eastern_series(missing_dates, ref_tz)
        west_s = collect_western_series(missing_dates, ref_tz)
        wf_snap = build_forecast_snapshot(
            period_type="daily",
            focus_date=missing_dates[0],
            eastern_series=east_s,
            western_series=west_s,
            market_data=market_data,
            weights_doc=weights_doc,
            rules_doc=rules_doc,
        )
        for asset_rec in wf_snap["assets"]:
            sym = asset_rec["symbol"]
            for day_rec in asset_rec["daily_series"]:
                if day_rec["date"] not in per_asset_preds[sym]:
                    per_asset_preds[sym][day_rec["date"]] = day_rec

    mode = "hybrid_snapshots" if covered_live > 0 else "walkforward_calibration"
    return per_asset_preds, mode


def run_periodic_review(
    review_type: str,
    as_of: date,
    store: MemoryStore,
    market_data: Dict[str, Any],
    ref_tz: ZoneInfo,
    update_memory: bool = True,
) -> Dict[str, Any]:
    """Execute backtest reconciliation, update weights.json & learned_rules.json, return report dict."""
    start_d, end_d = _review_window(review_type, as_of)
    weights_doc = store.load_weights()
    rules_doc = store.load_rules()
    weights_before = copy.deepcopy(weights_doc["assets"])
    lr = float(weights_doc.get("learning_rate", 0.05))

    per_asset_preds, eval_mode = _collect_daily_predictions_for_window(
        store=store,
        review_type=review_type,
        start_d=start_d,
        end_d=end_d,
        market_data=market_data,
        weights_doc=weights_doc,
        rules_doc=rules_doc,
        ref_tz=ref_tz,
    )

    asset_reports: List[Dict[str, Any]] = []
    all_tp_hits = 0
    all_tp_total = 0
    all_dir_hits = 0
    all_dir_total = 0
    all_pred_vols: List[float] = []
    all_real_vols: List[float] = []
    new_rules_added: List[Dict[str, Any]] = []

    for asset in ASSETS:
        sym = asset.symbol
        mkt = market_data["assets"][sym]
        realized = _compute_realized_series(mkt["history"], start_d, end_d)
        preds_map = per_asset_preds.get(sym, {})

        # Index realized trading days for ±1 trading day turning-point tolerance
        real_dates = [r["date"] for r in realized]
        real_by_date = {r["date"]: r for r in realized}

        tp_total = 0
        tp_hits = 0
        dir_total = 0
        dir_hits = 0
        pred_v_list: List[float] = []
        real_v_list: List[float] = []

        # Per-factor win tracking
        factor_hits = {k: 0 for k in FACTOR_KEYS}
        factor_trials = {k: 0 for k in FACTOR_KEYS}

        curve_points: List[Dict[str, Any]] = []

        for idx, r in enumerate(realized):
            d_str = r["date"]
            pred = preds_map.get(d_str)
            if not pred:
                curve_points.append({
                    "date": d_str,
                    "close": r["close"],
                    "ret_pct": r["ret_pct"],
                    "atr_ratio": r["atr_ratio"],
                    "pred_trend": None,
                    "pred_vol": None,
                    "tp_status": None,
                })
                continue

            p_trend = float(pred["trend_score"])
            p_vol = int(pred["volatility_level"])
            actual_ret = float(r["ret_pct"])
            pred_v_list.append(float(p_vol))
            real_v_list.append(float(r["atr_ratio"]))

            # 1. Direction accuracy (ignore near-neutral predictions |trend| < 0.35 or flat days)
            if abs(p_trend) >= 0.35 and abs(actual_ret) >= 0.05:
                dir_total += 1
                if (p_trend > 0 and actual_ret > 0) or (p_trend < 0 and actual_ret < 0):
                    dir_hits += 1

            # 2. Turning point hit rate: predicted high vol (>=4) hits if any day in [idx-1, idx, idx+1]
            #    had ATR ratio >= 1.5x or significant local pivot
            tp_status = None
            if p_vol >= 4:
                tp_total += 1
                neighbors = [
                    realized[j]
                    for j in range(max(0, idx - 1), min(len(realized), idx + 2))
                ]
                hit = any(n["is_turning_event"] for n in neighbors)
                if hit:
                    tp_hits += 1
                    tp_status = "hit"
                else:
                    tp_status = "miss"

            # 3. Per-factor directional / turning attribution
            raw_f = pred.get("raw_factors", {})
            for fk in FACTOR_KEYS:
                f_val = float(raw_f.get(fk, 0.0))
                if abs(f_val) >= 0.25 and abs(actual_ret) >= 0.05:
                    factor_trials[fk] += 1
                    if (f_val > 0 and actual_ret > 0) or (f_val < 0 and actual_ret < 0):
                        factor_hits[fk] += 1

            curve_points.append({
                "date": d_str,
                "close": r["close"],
                "ret_pct": r["ret_pct"],
                "atr_ratio": r["atr_ratio"],
                "pred_trend": p_trend,
                "pred_vol": p_vol,
                "tp_status": tp_status,
            })

        tp_rate = round((tp_hits / tp_total) * 100.0, 1) if tp_total > 0 else None
        dir_rate = round((dir_hits / dir_total) * 100.0, 1) if dir_total > 0 else None

        if len(pred_v_list) >= 3 and np.std(pred_v_list) > 1e-6 and np.std(real_v_list) > 1e-6:
            vol_corr = round(float(np.corrcoef(pred_v_list, real_v_list)[0, 1]), 3)
        else:
            vol_corr = 0.0

        all_tp_hits += tp_hits
        all_tp_total += tp_total
        all_dir_hits += dir_hits
        all_dir_total += dir_total
        all_pred_vols.extend(pred_v_list)
        all_real_vols.extend(real_v_list)

        # Self-learning weight update for this asset
        before_w = copy.deepcopy(weights_before[sym])
        after_raw = copy.deepcopy(before_w)
        factor_winrates: Dict[str, Optional[float]] = {}

        for fk in FACTOR_KEYS:
            trials = factor_trials[fk]
            if trials >= 2:
                wr = factor_hits[fk] / trials
                factor_winrates[fk] = round(wr * 100.0, 1)
                # Baseline = 0.50; reward above baseline, decay below baseline
                delta = lr * (wr - 0.50) * 2.0
                after_raw[fk] = max(WEIGHT_MIN, min(WEIGHT_MAX, before_w[fk] * (1.0 + delta)))
            else:
                factor_winrates[fk] = None

        after_w = store.normalize_asset_weights(after_raw)
        delta_w = {k: round(after_w[k] - before_w[k], 4) for k in FACTOR_KEYS}

        if update_memory:
            weights_doc["assets"][sym] = after_w

        # Extract learned rule when a clear regime pattern fails or outperforms strongly
        pct_52w = mkt["percentile_52w"]
        if dir_total >= 4 and dir_rate is not None and dir_rate < 42.0:
            if pct_52w >= 0.80:
                cond_key = "solar_term_high_52w"
                cond_txt = "节气窗口且处于52周高位"
                adj_txt = "波动+1, 方向反身下调"
                rule_obj = {
                    "id": f"auto_{sym}_{cond_key}",
                    "asset": sym,
                    "condition_key": cond_key,
                    "condition": cond_txt,
                    "trend_delta": -0.5,
                    "vol_delta": 1,
                    "adjustment": adj_txt,
                    "confidence": round(min(0.85, 0.55 + (50 - dir_rate) / 100.0), 2),
                    "source": f"{review_type}_{as_of.isoformat()}",
                }
                new_rules_added.append(rule_obj)
            elif pct_52w <= 0.25:
                cond_key = "month_break_low_52w"
                cond_txt = "月破日且处于52周低位"
                adj_txt = "低位出清, 方向反向修正"
                rule_obj = {
                    "id": f"auto_{sym}_{cond_key}",
                    "asset": sym,
                    "condition_key": cond_key,
                    "condition": cond_txt,
                    "trend_delta": 0.45,
                    "vol_delta": 1,
                    "adjustment": adj_txt,
                    "confidence": 0.62,
                    "source": f"{review_type}_{as_of.isoformat()}",
                }
                new_rules_added.append(rule_obj)

        asset_reports.append({
            "symbol": sym,
            "name_zh": asset.name_zh,
            "short_code": asset.short_code,
            "bars_evaluated": len(realized),
            "tp_hits": tp_hits,
            "tp_total": tp_total,
            "tp_hit_rate": tp_rate,
            "dir_hits": dir_hits,
            "dir_total": dir_total,
            "dir_accuracy": dir_rate,
            "vol_corr": vol_corr,
            "factor_winrates": factor_winrates,
            "weights_before": before_w,
            "weights_after": after_w,
            "weights_delta": delta_w,
            "curve": curve_points,
        })

    overall_tp_rate = round((all_tp_hits / all_tp_total) * 100.0, 1) if all_tp_total > 0 else 0.0
    overall_dir_rate = round((all_dir_hits / all_dir_total) * 100.0, 1) if all_dir_total > 0 else 0.0
    if len(all_pred_vols) >= 5 and np.std(all_pred_vols) > 1e-6 and np.std(all_real_vols) > 1e-6:
        overall_vol_corr = round(float(np.corrcoef(all_pred_vols, all_real_vols)[0, 1]), 3)
    else:
        overall_vol_corr = 0.0

    # Persist updated weights, learned rules, and review log
    if update_memory:
        weights_doc["review_count"] = int(weights_doc.get("review_count", 0)) + 1
        store.save_weights(weights_doc)

        if new_rules_added:
            existing_rules = rules_doc.get("rules", [])
            by_id = {r["id"]: r for r in existing_rules}
            for nr in new_rules_added:
                by_id[nr["id"]] = nr
            rules_doc["rules"] = list(by_id.values())
            store.save_rules(rules_doc)

    report = {
        "schema_version": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "review_type": review_type,
        "as_of": as_of.isoformat(),
        "window_start": start_d.isoformat(),
        "window_end": end_d.isoformat(),
        "eval_mode": eval_mode,
        "eval_mode_zh": {
            "live_snapshots": "实盘快照对账",
            "hybrid_snapshots": "快照+历史补齐",
            "walkforward_calibration": "历史基准校准",
        }[eval_mode],
        "overall": {
            "tp_hits": all_tp_hits,
            "tp_total": all_tp_total,
            "tp_hit_rate": overall_tp_rate,
            "dir_hits": all_dir_hits,
            "dir_total": all_dir_total,
            "dir_accuracy": overall_dir_rate,
            "vol_corr": overall_vol_corr,
            "review_count": weights_doc.get("review_count", 0),
        },
        "factor_labels": FACTOR_LABELS_ZH,
        "new_rules": new_rules_added,
        "assets": asset_reports,
    }

    if update_memory:
        store.append_review_log({
            "timestamp_utc": report["generated_utc"],
            "review_type": review_type,
            "as_of": as_of.isoformat(),
            "window": [start_d.isoformat(), end_d.isoformat()],
            "eval_mode": eval_mode,
            "overall": report["overall"],
            "new_rules_count": len(new_rules_added),
        })

    return report
