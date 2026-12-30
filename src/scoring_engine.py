"""Multi-Timeframe Resonance Scoring Engine.

Combines Eastern Calendar + Western Ephemeris + Market 52-week Reflexivity +
self-learned factor weights (weights.json) and learned rules (learned_rules.json).
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Tuple

from config.assets import ASSETS, ASSET_MAP, AssetSpec, FACTOR_KEYS, FACTOR_LABELS_ZH
from src.eastern_calendar import compute_wuxing_relation


# Period-layered factor multipliers (reflecting timeframe emphasis from specification)
PERIOD_FACTOR_SCALE: Dict[str, Dict[str, float]] = {
    "daily": {
        "east_wuxing_flow": 1.00,
        "east_solar_term": 0.90,
        "east_clash_break": 1.25,
        "east_hexagram_xiu": 0.85,
        "east_qimen": 1.00,
        "west_outer_aspect": 0.70,
        "west_inner_station": 1.05,
        "west_lunation_eclipse": 1.00,
        "west_moon_voc": 1.25,
        "west_natal_transit": 1.00,
    },
    "weekly": {
        "east_wuxing_flow": 1.05,
        "east_solar_term": 1.30,
        "east_clash_break": 0.95,
        "east_hexagram_xiu": 0.95,
        "east_qimen": 0.85,
        "west_outer_aspect": 0.95,
        "west_inner_station": 1.30,
        "west_lunation_eclipse": 1.15,
        "west_moon_voc": 0.80,
        "west_natal_transit": 1.15,
    },
    "monthly": {
        "east_wuxing_flow": 1.15,
        "east_solar_term": 1.25,
        "east_clash_break": 0.75,
        "east_hexagram_xiu": 1.30,
        "east_qimen": 0.80,
        "west_outer_aspect": 1.30,
        "west_inner_station": 1.25,
        "west_lunation_eclipse": 1.30,
        "west_moon_voc": 0.50,
        "west_natal_transit": 1.15,
    },
    "yearly": {
        "east_wuxing_flow": 1.40,
        "east_solar_term": 1.00,
        "east_clash_break": 0.50,
        "east_hexagram_xiu": 1.10,
        "east_qimen": 0.60,
        "west_outer_aspect": 1.50,
        "west_inner_station": 0.90,
        "west_lunation_eclipse": 1.35,
        "west_moon_voc": 0.30,
        "west_natal_transit": 1.20,
    },
}


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _score_asset_day(
    asset: AssetSpec,
    east_day: Dict[str, Any],
    west_day: Dict[str, Any],
    market_asset: Dict[str, Any],
    asset_weights: Dict[str, float],
    rules: List[Dict[str, Any]],
    period_type: str,
) -> Dict[str, Any]:
    """Score one asset on one calendar/trading day and return factor-level attribution."""
    scale = PERIOD_FACTOR_SCALE.get(period_type, PERIOD_FACTOR_SCALE["daily"])
    pct_52w = float(market_asset.get("percentile_52w", 0.5))

    # --- EASTERN FACTORS (raw signals in roughly [-2.0, +2.0], vol >= 0) ---
    gz = east_day["ganzhi"]
    w_year = 0.5 * compute_wuxing_relation(gz["year_elements"][0], asset.wuxing_weights) + \
             0.5 * compute_wuxing_relation(gz["year_elements"][1], asset.wuxing_weights)
    w_month = 0.5 * compute_wuxing_relation(gz["month_elements"][0], asset.wuxing_weights) + \
              0.5 * compute_wuxing_relation(gz["month_elements"][1], asset.wuxing_weights)
    w_day = 0.5 * compute_wuxing_relation(gz["day_elements"][0], asset.wuxing_weights) + \
            0.5 * compute_wuxing_relation(gz["day_elements"][1], asset.wuxing_weights)

    if period_type == "yearly":
        raw_wuxing = 0.55 * w_year + 0.30 * w_month + 0.15 * w_day + asset.period9_bias * 0.8
    elif period_type == "monthly":
        raw_wuxing = 0.30 * w_year + 0.50 * w_month + 0.20 * w_day + asset.period9_bias * 0.5
    else:
        raw_wuxing = 0.20 * w_year + 0.30 * w_month + 0.50 * w_day + asset.period9_bias * 0.35

    # Solar term turning effect: amplifies volatility near ±2 days; direction nudged by reflexivity
    st_info = east_day["solar_term"]
    st_vol = 0.0
    raw_solar_term = 0.0
    if st_info["in_turning_window"]:
        nearest = st_info["nearest"]
        prox = max(0.25, 1.0 - nearest["abs_days"] / 2.2)
        major_mult = 1.35 if nearest["is_major"] else 1.0
        st_vol = 1.15 * prox * major_mult
        # Turning point leans counter to extreme 52w positioning
        reflex_sign = -0.65 if pct_52w > 0.72 else (0.65 if pct_52w < 0.28 else 0.15)
        raw_solar_term = reflex_sign * prox * major_mult

    # Clash / Break / JianChu
    jc = east_day["jianchu"]
    rel = east_day["relations"]
    raw_clash = jc["bias"] * 0.85
    clash_vol = max(0.0, jc["vol"])
    if rel["is_year_break"]:
        raw_clash -= 0.75
        clash_vol += 0.90
    if rel["is_month_break"]:
        raw_clash -= 0.65
        clash_vol += 0.80
    if rel["is_month_combine"]:
        raw_clash += 0.45
    if rel["is_year_combine"]:
        raw_clash += 0.30
    if rel["is_three_harmony"]:
        raw_clash += 0.35

    # Hexagram + 28 Xiu
    raw_hex_xiu = east_day["hexagram"]["bias"] * 0.65 + east_day["xiu"]["bias"] * 0.85
    hex_vol = 0.25 if east_day["hexagram"]["yang"] in (0, 6) else 0.0

    # Qimen Dunjia
    qimen = east_day["qimen"]
    raw_qimen = qimen["gate_score"] * 0.85 + (0.15 if qimen["dun"] == "阳遁" else -0.15)
    qimen_vol = 0.35 if qimen["zhishi"] in ("惊门", "伤门", "死门") else 0.10

    # --- WESTERN FACTORS ---
    rulers = set(asset.rulers)

    # Outer planet major aspects
    raw_outer = 0.0
    outer_vol = 0.0
    for asp in west_day["outer_aspects"]:
        mult = 1.45 if (asp["p1"] in rulers or asp["p2"] in rulers) else 0.75
        raw_outer += asp["sentiment"] * mult * 0.70
        outer_vol += asp["vol"] * mult * 0.45
    raw_outer = _clamp(raw_outer, -2.0, 2.0)

    # Inner planet stations + inner aspects cluster
    raw_inner = 0.0
    inner_vol = 0.0
    has_inner_station = False
    for st in west_day["nearby_stations"]:
        prox = max(0.25, 1.0 - abs(st["delta_days"]) / (3.2 if st["is_inner"] else 5.2))
        ruler_m = 1.40 if st["planet"] in rulers else 1.0
        if st["is_inner"]:
            has_inner_station = True
        inner_vol += (1.15 if st["is_inner"] else 0.80) * prox * ruler_m
        # SR leans reversal/caution; SD leans relief/rebound
        st_dir = -0.60 if st["kind"] == "SR" else 0.45
        raw_inner += st_dir * prox * ruler_m
    for asp in west_day["inner_aspects"]:
        mult = 1.35 if (asp["p1"] in rulers or asp["p2"] in rulers) else 0.65
        raw_inner += asp["sentiment"] * mult * 0.40
        inner_vol += asp["vol"] * mult * 0.25
    raw_inner = _clamp(raw_inner, -2.2, 2.2)

    # Lunations & Eclipses
    raw_lun = 0.0
    lun_vol = 0.0
    for ec in west_day["nearby_eclipses"]:
        prox = max(0.3, 1.0 - abs(ec["delta_days"]) / 5.2)
        lun_vol += 1.55 * prox
        # Eclipses strongly trigger mean reversion at extreme levels
        ec_dir = -0.90 if pct_52w > 0.65 else (0.75 if pct_52w < 0.35 else -0.35)
        raw_lun += ec_dir * prox
    for lu in west_day["nearby_lunations"]:
        prox = max(0.3, 1.0 - abs(lu["delta_days"]) / 2.0)
        lun_vol += 0.75 * prox
        # Classic New Moon bullish inflection / Full Moon climax caution
        lu_dir = 0.55 if lu["kind"] == "new_moon" else -0.50
        raw_lun += lu_dir * prox
    raw_lun = _clamp(raw_lun, -2.2, 2.2)

    # Moon aspects + VOC filter
    raw_moon = 0.0
    moon_vol = 0.0
    for ma in west_day["moon_aspects"]:
        mult = 1.30 if ma["target"] in rulers else 0.70
        raw_moon += ma["sentiment"] * mult * 0.35
        moon_vol += ma["vol"] * mult * 0.20
    voc_hours = float(west_day["voc_session_hours"])
    if voc_hours >= 2.0:
        # VOC dampens clean trend continuation and warns of whipsaws/false breakouts
        raw_moon *= 0.55
        moon_vol += 0.45
    raw_moon = _clamp(raw_moon, -1.8, 1.8)

    # Natal Transits + Heliocentric + Gann 45°
    raw_natal = 0.0
    natal_vol = 0.0
    for nt in west_day["natal_transits"].get(asset.symbol, []):
        raw_natal += nt["sentiment"] * 0.65
        natal_vol += nt["vol"] * 0.45
    if west_day["gann_seasonal"]["in_window"]:
        natal_vol += 0.55
        raw_natal += (-0.30 if pct_52w > 0.70 else (0.30 if pct_52w < 0.30 else 0.0))
    if west_day["heliocentric_hits"]:
        natal_vol += min(0.75, 0.30 * len(west_day["heliocentric_hits"]))
    if west_day["heliocentric_cardinal"]:
        natal_vol += 0.35
    raw_natal = _clamp(raw_natal, -2.2, 2.2)

    raw_factors: Dict[str, float] = {
        "east_wuxing_flow": round(raw_wuxing, 4),
        "east_solar_term": round(raw_solar_term, 4),
        "east_clash_break": round(raw_clash, 4),
        "east_hexagram_xiu": round(raw_hex_xiu, 4),
        "east_qimen": round(raw_qimen, 4),
        "west_outer_aspect": round(raw_outer, 4),
        "west_inner_station": round(raw_inner, 4),
        "west_lunation_eclipse": round(raw_lun, 4),
        "west_moon_voc": round(raw_moon, 4),
        "west_natal_transit": round(raw_natal, 4),
    }

    # Weighted contributions
    contrib: Dict[str, float] = {}
    for k in FACTOR_KEYS:
        w = float(asset_weights.get(k, 1.0))
        contrib[k] = round(raw_factors[k] * w * scale[k], 4)

    east_keys = FACTOR_KEYS[:5]
    west_keys = FACTOR_KEYS[5:]

    # Smoothly map raw weighted sums into [-5.0, +5.0] using tanh-like soft saturation
    east_raw_sum = sum(contrib[k] for k in east_keys)
    west_raw_sum = sum(contrib[k] for k in west_keys)
    eastern_score = round(5.0 * math.tanh(east_raw_sum / 3.2), 2)
    western_score = round(5.0 * math.tanh(west_raw_sum / 3.2), 2)

    raw_trend = 0.50 * eastern_score + 0.50 * western_score

    # 52-week Reflexivity Adjustment (反身性修正)
    reflex_adj = 0.0
    if pct_52w >= 0.85:
        if raw_trend > 0:
            # Temper chasing at extreme 52w highs
            reflex_adj = -0.30 * raw_trend
        else:
            # Amplify bearish reversal signals at extreme highs
            reflex_adj = -0.45
    elif pct_52w <= 0.15:
        if raw_trend < 0:
            reflex_adj = -0.30 * raw_trend
        else:
            reflex_adj = 0.45

    trend_score = raw_trend + reflex_adj

    # Volatility Score -> discrete level 1..5
    vol_raw = (
        st_vol
        + clash_vol
        + hex_vol
        + qimen_vol
        + outer_vol
        + inner_vol
        + lun_vol
        + moon_vol
        + natal_vol
    )
    # Divergent East vs West adds volatility!
    ew_divergence = abs(eastern_score - western_score)
    if (eastern_score * western_score < 0) and ew_divergence >= 1.8:
        vol_raw += 0.90

    # Apply learned rules from ./memory/learned_rules.json
    applied_rules: List[str] = []
    vol_rule_delta = 0
    for rule in rules:
        if rule.get("asset") not in (asset.symbol, "ALL"):
            continue
        ck = rule.get("condition_key", "")
        triggered = False
        if ck == "inner_station_high_52w" and has_inner_station and pct_52w >= 0.78:
            triggered = True
        elif ck == "long_voc_session" and voc_hours >= 3.0:
            triggered = True
        elif ck == "eclipse_extreme_52w" and west_day["nearby_eclipses"] and (pct_52w >= 0.80 or pct_52w <= 0.20):
            triggered = True
        elif ck == "solar_term_high_52w" and st_info["in_turning_window"] and pct_52w >= 0.82:
            triggered = True
        elif ck == "month_break_low_52w" and rel["is_month_break"] and pct_52w <= 0.25:
            triggered = True
        elif ck == "east_west_conflict" and (eastern_score * western_score < 0) and ew_divergence >= 2.2:
            triggered = True

        if triggered:
            if "trend_scale" in rule:
                trend_score *= float(rule["trend_scale"])
            trend_score += float(rule.get("trend_delta", 0.0))
            vol_rule_delta += int(rule.get("vol_delta", 0))
            applied_rules.append(rule.get("condition", ck))

    trend_score = round(_clamp(trend_score, -5.0, 5.0), 2)

    # Map continuous vol_raw into integer 1..5
    if vol_raw >= 5.2:
        vol_lvl = 5
    elif vol_raw >= 3.8:
        vol_lvl = 4
    elif vol_raw >= 2.5:
        vol_lvl = 3
    elif vol_raw >= 1.4:
        vol_lvl = 2
    else:
        vol_lvl = 1
    vol_lvl = int(_clamp(vol_lvl + vol_rule_delta, 1, 5))

    # Confluence Status Badge
    if eastern_score >= 0.65 and western_score >= 0.65 and trend_score >= 0.75:
        confluence = "多头共振"
    elif eastern_score <= -0.65 and western_score <= -0.65 and trend_score <= -0.75:
        confluence = "空头共振"
    elif vol_lvl >= 4 or ((eastern_score * western_score < 0) and ew_divergence >= 1.8):
        confluence = "高波分歧"
    else:
        confluence = "中性"

    return {
        "date": east_day["date"],
        "eastern_score": eastern_score,
        "western_score": western_score,
        "trend_score": trend_score,
        "volatility_level": vol_lvl,
        "volatility_raw": round(vol_raw, 2),
        "confluence_status": confluence,
        "raw_factors": raw_factors,
        "factor_contributions": contrib,
        "applied_rules": applied_rules,
    }


def _extract_timeline_markers(east_day: Dict[str, Any], west_day: Dict[str, Any]) -> List[Dict[str, str]]:
    """Extract ultra-concise (<=12 char) trigger badges for the Turning Point Timeline."""
    markers: List[Dict[str, str]] = []
    st = east_day["solar_term"]
    if st["is_exact_day"] and st["nearest"]:
        markers.append({"icon": "⚡", "kind": "solar_term", "label": f"⚡{st['nearest']['name']}"})
    elif st["in_turning_window"] and st["nearest"] and st["nearest"]["is_major"]:
        markers.append({"icon": "⚡", "kind": "solar_term_win", "label": f"⚡{st['nearest']['name']}窗"})

    for ec in west_day["nearby_eclipses"]:
        if abs(ec["delta_days"]) <= 1.2:
            markers.append({"icon": "🌑", "kind": "eclipse", "label": f"🌑{ec['label'][:6]}"})

    for lu in west_day["nearby_lunations"]:
        if abs(lu["delta_days"]) <= 0.75:
            icon = "🌑" if lu["kind"] == "new_moon" else "🌕"
            markers.append({"icon": icon, "kind": "lunation", "label": f"{icon}{lu['label']}"})

    for stn in west_day["nearby_stations"]:
        if abs(stn["delta_days"]) <= 1.2:
            markers.append({"icon": "↺", "kind": "station", "label": f"↺{stn['label']}"})

    if west_day["voc_session_hours"] >= 2.0:
        markers.append({"icon": "⚠️", "kind": "voc", "label": f"⚠️月空亡{west_day['voc_session_hours']:.0f}h"})

    rel = east_day["relations"]
    if rel["is_year_break"]:
        markers.append({"icon": "💥", "kind": "break", "label": "💥岁破日"})
    elif rel["is_month_break"] or east_day["jianchu"]["name"] == "破":
        markers.append({"icon": "💥", "kind": "break", "label": "💥月破日"})

    if west_day["gann_seasonal"]["in_window"] and not any(m["kind"] == "solar_term" for m in markers):
        markers.append({"icon": "◆", "kind": "gann", "label": "◆江恩45°"})

    # Deduplicate by label, cap at 3 per day to stay crisp
    dedup: List[Dict[str, str]] = []
    seen = set()
    for m in markers:
        if m["label"] not in seen:
            seen.add(m["label"])
            dedup.append(m)
    return dedup[:3]


def build_forecast_snapshot(
    period_type: str,
    focus_date: date,
    eastern_series: Dict[str, Any],
    western_series: Dict[str, Any],
    market_data: Dict[str, Any],
    weights_doc: Dict[str, Any],
    rules_doc: Dict[str, Any],
) -> Dict[str, Any]:
    """Run full multi-asset scoring across the entire target horizon and assemble structured snapshot."""
    east_days = eastern_series["days"]
    west_days = western_series["days"]
    assert len(east_days) == len(west_days)

    weights_by_asset = weights_doc["assets"]
    rules_list = rules_doc.get("rules", [])

    # Score every asset on every day in the window
    asset_timelines: Dict[str, List[Dict[str, Any]]] = {a.symbol: [] for a in ASSETS}
    for ed, wd in zip(east_days, west_days):
        for asset in ASSETS:
            res = _score_asset_day(
                asset=asset,
                east_day=ed,
                west_day=wd,
                market_asset=market_data["assets"][asset.symbol],
                asset_weights=weights_by_asset[asset.symbol],
                rules=rules_list,
                period_type=period_type,
            )
            asset_timelines[asset.symbol].append(res)

    # Compute summary scorecard per asset for the requested period
    # For 'daily': primary focus is focus_date (day index 0); for 'weekly'/'monthly'/'yearly': aggregate window!
    focus_str = focus_date.isoformat()
    summary_assets: List[Dict[str, Any]] = []

    for asset in ASSETS:
        tl = asset_timelines[asset.symbol]
        mkt = market_data["assets"][asset.symbol]
        w_map = weights_by_asset[asset.symbol]

        if period_type == "daily":
            focus_rec = next((x for x in tl if x["date"] == focus_str), tl[0])
            east_sc = focus_rec["eastern_score"]
            west_sc = focus_rec["western_score"]
            trend_sc = focus_rec["trend_score"]
            vol_lvl = focus_rec["volatility_level"]
            conf = focus_rec["confluence_status"]
            contrib = focus_rec["factor_contributions"]
            raw_fac = focus_rec["raw_factors"]
            applied = focus_rec["applied_rules"]
        else:
            east_sc = round(sum(x["eastern_score"] for x in tl) / len(tl), 2)
            west_sc = round(sum(x["western_score"] for x in tl) / len(tl), 2)
            trend_sc = round(sum(x["trend_score"] for x in tl) / len(tl), 2)
            # Period volatility reflects peak risk days (top quartile average)
            sorted_v = sorted((x["volatility_level"] for x in tl), reverse=True)
            top_n = max(1, len(sorted_v) // 4)
            vol_lvl = int(round(sum(sorted_v[:top_n]) / top_n))
            if east_sc >= 0.55 and west_sc >= 0.55 and trend_sc >= 0.60:
                conf = "多头共振"
            elif east_sc <= -0.55 and west_sc <= -0.55 and trend_sc <= -0.60:
                conf = "空头共振"
            elif vol_lvl >= 4 or (east_sc * west_sc < 0 and abs(east_sc - west_sc) >= 1.5):
                conf = "高波分歧"
            else:
                conf = "中性"
            contrib = {
                k: round(sum(x["factor_contributions"][k] for x in tl) / len(tl), 4)
                for k in FACTOR_KEYS
            }
            raw_fac = {
                k: round(sum(x["raw_factors"][k] for x in tl) / len(tl), 4)
                for k in FACTOR_KEYS
            }
            applied = sorted({r for x in tl for r in x["applied_rules"]})

        # Top turning point windows for this asset across the forecast horizon
        turning_days = [
            {
                "date": x["date"],
                "volatility_level": x["volatility_level"],
                "trend_score": x["trend_score"],
                "confluence_status": x["confluence_status"],
            }
            for x in tl
            if x["volatility_level"] >= 4
        ]

        summary_assets.append({
            "symbol": asset.symbol,
            "name_zh": asset.name_zh,
            "short_code": asset.short_code,
            "wuxing": "/".join(asset.wuxing),
            "rulers": [r for r in asset.rulers],
            "close": mkt["close"],
            "ret_1d_pct": mkt["ret_1d_pct"],
            "atr_pct": mkt["atr_pct"],
            "percentile_52w": mkt["percentile_52w"],
            "regime_52w": mkt["regime_52w"],
            "eastern_score": east_sc,
            "western_score": west_sc,
            "trend_score": trend_sc,
            "volatility_level": vol_lvl,
            "confluence_status": conf,
            "raw_factors": raw_fac,
            "factor_contributions": contrib,
            "factor_weights": w_map,
            "applied_rules": applied,
            "turning_days": turning_days,
            "daily_series": [
                {
                    "date": x["date"],
                    "eastern_score": x["eastern_score"],
                    "western_score": x["western_score"],
                    "trend_score": x["trend_score"],
                    "volatility_level": x["volatility_level"],
                    "confluence_status": x["confluence_status"],
                    "raw_factors": x["raw_factors"],
                }
                for x in tl
            ],
            "klines": mkt["klines"],
        })

    # Shared Turning Point Timeline across the forecast horizon
    timeline_days: List[Dict[str, Any]] = []
    for idx, (ed, wd) in enumerate(zip(east_days, west_days)):
        vols = [asset_timelines[a.symbol][idx]["volatility_level"] for a in ASSETS]
        trends = [asset_timelines[a.symbol][idx]["trend_score"] for a in ASSETS]
        avg_vol = round(sum(vols) / len(vols), 2)
        max_vol = max(vols)
        avg_trend = round(sum(trends) / len(trends), 2)
        markers = _extract_timeline_markers(ed, wd)
        timeline_days.append({
            "date": ed["date"],
            "day_gz": ed["ganzhi"]["day"],
            "jianchu": ed["jianchu"]["name"],
            "qimen": ed["qimen"]["label"],
            "zhishi": ed["qimen"]["zhishi"],
            "moon_sign": wd["moon_sign"],
            "voc_hours": wd["voc_session_hours"],
            "avg_vol": avg_vol,
            "max_vol": max_vol,
            "avg_trend": avg_trend,
            "markers": markers,
            "per_asset_vol": {a.short_code: asset_timelines[a.symbol][idx]["volatility_level"] for a in ASSETS},
        })

    focus_east = next((d for d in east_days if d["date"] == focus_str), east_days[0])
    focus_west = next((d for d in west_days if d["date"] == focus_str), west_days[0])

    return {
        "schema_version": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "period_type": period_type,
        "focus_date": focus_str,
        "horizon_start": east_days[0]["date"],
        "horizon_end": east_days[-1]["date"],
        "macro_context": {
            "yun": focus_east["period_yun"]["name"],
            "ganzhi": f"{focus_east['ganzhi']['year']}年 {focus_east['ganzhi']['month']}月 {focus_east['ganzhi']['day']}日",
            "solar_term": focus_east["solar_term"]["active"],
            "hexagram": f"{focus_east['hexagram']['symbol']}{focus_east['hexagram']['name']}",
            "jianchu": focus_east["jianchu"]["tag"],
            "xiu": f"{focus_east['xiu']['name']}宿({focus_east['xiu']['luck']})",
            "qimen": f"{focus_east['qimen']['label']}·{focus_east['qimen']['zhishi']}",
            "moon_sign": f"月入{focus_west['moon_sign']}",
            "retrograde": [p for p in focus_west["retrograde_planets"]],
            "voc_session_hours": focus_west["voc_session_hours"],
            "lichun_bazi": eastern_series["lichun_bazi"]["bazi_str"],
        },
        "weights_review_count": weights_doc.get("review_count", 0),
        "factor_labels": FACTOR_LABELS_ZH,
        "assets": summary_assets,
        "timeline": timeline_days,
    }
