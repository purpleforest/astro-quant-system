"""Eastern Calendar Layer: exact Solar Terms, GanZhi, 12 JianChu, 28 Xiu, 12 Hexagrams, Qimen Dunjia."""

from __future__ import annotations

from datetime import datetime, date, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

try:
    from lunar_python import Solar
except ImportError as exc:
    raise RuntimeError(
        "Missing required library 'lunar-python'. Install via pip install lunar-python."
    ) from exc

CST = ZoneInfo("Asia/Shanghai")

GAN_LIST = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
ZHI_LIST = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

JIAZI_60 = [GAN_LIST[i % 10] + ZHI_LIST[i % 12] for i in range(60)]

GAN_WUXING = {
    "甲": "木", "乙": "木",
    "丙": "火", "丁": "火",
    "戊": "土", "己": "土",
    "庚": "金", "辛": "金",
    "壬": "水", "癸": "水",
}

ZHI_WUXING = {
    "子": "水", "亥": "水",
    "寅": "木", "卯": "木",
    "巳": "火", "午": "火",
    "申": "金", "酉": "金",
    "辰": "土", "戌": "土", "丑": "土", "未": "土",
}

# WuXing cycle: A generates B, A controls B
GENERATES = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
CONTROLS = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}

# Six Clashes (六冲)
SIX_CLASH = {
    "子": "午", "午": "子",
    "丑": "未", "未": "丑",
    "寅": "申", "申": "寅",
    "卯": "酉", "酉": "卯",
    "辰": "戌", "戌": "辰",
    "巳": "亥", "亥": "巳",
}

# Six Combinations (六合)
SIX_COMBINE = {
    "子": "丑", "丑": "子",
    "寅": "亥", "亥": "寅",
    "卯": "戌", "戌": "卯",
    "辰": "酉", "酉": "辰",
    "巳": "申", "申": "巳",
    "午": "未", "未": "午",
}

# Three Harmonies (三合)
THREE_HARMONY_GROUPS = [
    {"申", "子", "辰"},  # Water
    {"亥", "卯", "未"},  # Wood
    {"寅", "午", "戌"},  # Fire
    {"巳", "酉", "丑"},  # Metal
]

# Twelve Sovereign Hexagrams (十二消息卦) by exact solar-term month branch
MONTH_HEXAGRAM: Dict[str, Dict[str, Any]] = {
    "子": {"name": "地雷复", "symbol": "䷗", "yang": 1, "bias": 0.55, "tag": "一阳初生"},
    "丑": {"name": "地泽临", "symbol": "䷒", "yang": 2, "bias": 0.90, "tag": "二阳浸长"},
    "寅": {"name": "地天泰", "symbol": "䷊", "yang": 3, "bias": 1.25, "tag": "三阳开泰"},
    "卯": {"name": "雷天大壮", "symbol": "䷡", "yang": 4, "bias": 1.05, "tag": "四阳壮盛"},
    "辰": {"name": "泽天夬", "symbol": "䷪", "yang": 5, "bias": 0.65, "tag": "五阳决阴"},
    "巳": {"name": "乾为天", "symbol": "䷀", "yang": 6, "bias": 0.25, "tag": "纯阳亢极"},
    "午": {"name": "天风姤", "symbol": "䷫", "yang": 5, "bias": -0.55, "tag": "一阴始生"},
    "未": {"name": "天山遁", "symbol": "䷠", "yang": 4, "bias": -0.90, "tag": "二阴退避"},
    "申": {"name": "天地否", "symbol": "䷋", "yang": 3, "bias": -1.20, "tag": "天地否塞"},
    "酉": {"name": "风地观", "symbol": "䷓", "yang": 2, "bias": -0.80, "tag": "四阴观望"},
    "戌": {"name": "山地剥", "symbol": "䷖", "yang": 1, "bias": -1.10, "tag": "五阴剥阳"},
    "亥": {"name": "坤为地", "symbol": "䷁", "yang": 0, "bias": -0.25, "tag": "纯阴蓄势"},
}

# 12 JianChu officers scoring (trend bias, volatility adder)
JIANCHU_SCORES: Dict[str, Tuple[float, float, str]] = {
    "建": (0.30, 0.25, "建日启势"),
    "除": (0.45, 0.35, "除旧布新"),
    "满": (0.50, 0.30, "满日盈盛"),
    "平": (0.05, 0.00, "平日均衡"),
    "定": (0.35, -0.10, "定日稳固"),
    "执": (0.10, 0.10, "执日僵持"),
    "破": (-1.10, 1.10, "破日剧震"),
    "危": (-0.65, 0.85, "危日高波"),
    "成": (0.85, 0.15, "成日顺成"),
    "收": (-0.15, 0.20, "收日获利"),
    "开": (0.75, 0.35, "开日突破"),
    "闭": (-0.55, 0.30, "闭日收敛"),
}

# Qimen Dunjia 24 Solar Terms -> (Upper, Middle, Lower) Ju numbers & Yang/Yin polarity
QIMEN_TABLE: Dict[str, Tuple[str, Tuple[int, int, int]]] = {
    "冬至": ("阳遁", (1, 7, 4)), "小寒": ("阳遁", (2, 8, 5)), "大寒": ("阳遁", (3, 9, 6)),
    "立春": ("阳遁", (8, 5, 2)), "雨水": ("阳遁", (9, 6, 3)), "惊蛰": ("阳遁", (1, 7, 4)),
    "春分": ("阳遁", (3, 9, 6)), "清明": ("阳遁", (4, 1, 7)), "谷雨": ("阳遁", (5, 2, 8)),
    "立夏": ("阳遁", (4, 1, 7)), "小满": ("阳遁", (5, 2, 8)), "芒种": ("阳遁", (6, 3, 9)),
    "夏至": ("阴遁", (9, 3, 6)), "小暑": ("阴遁", (8, 2, 5)), "大暑": ("阴遁", (7, 1, 4)),
    "立秋": ("阴遁", (2, 5, 8)), "处暑": ("阴遁", (1, 4, 7)), "白露": ("阴遁", (9, 3, 6)),
    "秋分": ("阴遁", (7, 1, 4)), "寒露": ("阴遁", (6, 9, 3)), "霜降": ("阴遁", (5, 8, 2)),
    "立冬": ("阴遁", (6, 9, 3)), "小雪": ("阴遁", (5, 8, 2)), "大雪": ("阴遁", (4, 7, 1)),
}

# Normalize lunar-python traditional / simplified JieQi keys
JIEQI_NORM = {
    "驚蟄": "惊蛰", "穀雨": "谷雨", "小滿": "小满", "芒種": "芒种",
    "處暑": "处暑", "寒露": "寒露", "霜降": "霜降", "立冬": "立冬",
    "小雪": "小雪", "大雪": "大雪", "冬至": "冬至", "小寒": "小寒",
    "大寒": "大寒", "立春": "立春", "雨水": "雨水", "春分": "春分",
    "清明": "清明", "立夏": "立夏", "夏至": "夏至", "小暑": "小暑",
    "大暑": "大暑", "立秋": "立秋", "白露": "白露", "秋分": "秋分",
    "DA_XUE": "大雪", "DONG_ZHI": "冬至", "XIAO_HAN": "小寒", "DA_HAN": "大寒",
    "LI_CHUN": "立春", "YU_SHUI": "雨水", "JING_ZHE": "惊蛰", "CHUN_FEN": "春分",
    "QING_MING": "清明", "GU_YU": "谷雨", "LI_XIA": "立夏", "XIAO_MAN": "小满",
    "MANG_ZHONG": "芒种", "XIA_ZHI": "夏至", "XIAO_SHU": "小暑", "DA_SHU": "大暑",
    "LI_QIU": "立秋", "CHU_SHU": "处暑", "BAI_LU": "白露", "QIU_FEN": "秋分",
    "HAN_LU": "寒露", "SHUANG_JIANG": "霜降", "LI_DONG": "立冬", "XIAO_XUE": "小雪",
}

QIMEN_STARS = {
    1: "天蓬", 2: "天芮", 3: "天冲", 4: "天辅",
    5: "天禽", 6: "天心", 7: "天柱", 8: "天任", 9: "天英",
}
QIMEN_GATES = {
    1: "休门", 2: "死门", 3: "伤门", 4: "杜门",
    5: "死门", 6: "开门", 7: "惊门", 8: "生门", 9: "景门",
}
GATE_SENTIMENT = {
    "开门": 0.90, "生门": 1.00, "休门": 0.55, "景门": 0.25,
    "杜门": -0.25, "伤门": -0.55, "惊门": -0.70, "死门": -0.95,
}
XUNSHOU_MAP = {
    0: ("甲子戊", ["戌", "亥"]),
    10: ("甲戌己", ["申", "酉"]),
    20: ("甲申庚", ["午", "未"]),
    30: ("甲午辛", ["辰", "巳"]),
    40: ("甲辰壬", ["寅", "卯"]),
    50: ("甲寅癸", ["子", "丑"]),
}

# Major turning-point Jie (节) vs ZhongQi (气) — 4 Li + 2 Fen + 2 Zhi have extra weight
MAJOR_SOLAR_TERMS = {"立春", "春分", "立夏", "夏至", "立秋", "秋分", "立冬", "冬至"}


def _normalize_jq_name(raw: str) -> str:
    return JIEQI_NORM.get(raw, raw)


def _solar_to_utc_dt(solar_obj: Solar) -> datetime:
    dt_cst = datetime(
        solar_obj.getYear(),
        solar_obj.getMonth(),
        solar_obj.getDay(),
        solar_obj.getHour(),
        solar_obj.getMinute(),
        solar_obj.getSecond(),
        tzinfo=CST,
    )
    return dt_cst.astimezone(timezone.utc)


def get_solar_terms_in_range(start_dt_utc: datetime, end_dt_utc: datetime) -> List[Dict[str, Any]]:
    """Collect exact astronomical Solar Terms across all years spanning [start, end]."""
    seen = set()
    terms: List[Dict[str, Any]] = []
    years = range(start_dt_utc.year - 1, end_dt_utc.year + 2)
    for yr in years:
        # Sample mid-year solar date to get the year's full JieQiTable
        lunar = Solar.fromYmdHms(yr, 6, 15, 12, 0, 0).getLunar()
        table = lunar.getJieQiTable()
        for raw_name, s_obj in table.items():
            name = _normalize_jq_name(raw_name)
            if name not in QIMEN_TABLE:
                continue
            dt_utc = _solar_to_utc_dt(s_obj)
            key = (name, dt_utc.strftime("%Y-%m-%dT%H:%M"))
            if key in seen:
                continue
            seen.add(key)
            if start_dt_utc - timedelta(days=20) <= dt_utc <= end_dt_utc + timedelta(days=20):
                terms.append({
                    "name": name,
                    "utc": dt_utc.isoformat(),
                    "cst": dt_utc.astimezone(CST).strftime("%Y-%m-%d %H:%M"),
                    "date_cst": dt_utc.astimezone(CST).strftime("%Y-%m-%d"),
                    "is_major": name in MAJOR_SOLAR_TERMS,
                })
    terms.sort(key=lambda x: x["utc"])
    return terms


def compute_wuxing_relation(env_element: str, asset_wuxing_weights: Dict[str, float]) -> float:
    """Return signed score [-1, +1] of environmental element acting on asset elements."""
    total = 0.0
    for a_elem, w in asset_wuxing_weights.items():
        if env_element == a_elem:
            rel = 0.65  # 比和 (Supportive resonance)
        elif GENERATES.get(env_element) == a_elem:
            rel = 1.00  # 生我 (Direct nourishment -> bullish)
        elif GENERATES.get(a_elem) == env_element:
            rel = -0.35  # 我生 (Energy drain -> mild pullback)
        elif CONTROLS.get(env_element) == a_elem:
            rel = -1.00  # 克我 (Direct suppression -> bearish)
        elif CONTROLS.get(a_elem) == env_element:
            rel = 0.30  # 我克 (Wealth/control -> moderate bullish with friction)
        else:
            rel = 0.0
        total += rel * w
    return round(total, 4)


def get_period_info(year: int) -> Dict[str, Any]:
    """Return San Yuan Jiu Yun (三元九运) macro era."""
    if 2024 <= year <= 2043:
        return {"yun": 9, "name": "九紫离火运", "element": "火", "span": "2024-2043"}
    if 2004 <= year <= 2023:
        return {"yun": 8, "name": "八白艮土运", "element": "土", "span": "2004-2023"}
    return {"yun": 1, "name": "一白坎水运", "element": "水", "span": "2044-2063"}


def compute_qimen_params(day_gz: str, hour_gz: str, current_term_name: str) -> Dict[str, Any]:
    """Compute authentic ChaiBu Qimen Dunjia polarity, Ju number, XunShou, ZhiFu, ZhiShi."""
    dun_type, ju_triplet = QIMEN_TABLE.get(current_term_name, ("阳遁", (1, 7, 4)))
    idx = JIAZI_60.index(day_gz) if day_gz in JIAZI_60 else 0
    futou_idx = (idx // 5) * 5
    futou_zhi = JIAZI_60[futou_idx][1]
    if futou_zhi in ("子", "午", "卯", "酉"):
        yuan_idx, yuan_name = 0, "上元"
    elif futou_zhi in ("寅", "申", "巳", "亥"):
        yuan_idx, yuan_name = 1, "中元"
    else:
        yuan_idx, yuan_name = 2, "下元"
    ju_num = ju_triplet[yuan_idx]

    # XunShou & KongWang from Day GanZhi (and Hour GanZhi for daily opening chart)
    h_idx = JIAZI_60.index(hour_gz) if hour_gz in JIAZI_60 else idx
    xun_base = (h_idx // 10) * 10
    xunshou, void_branches = XUNSHOU_MAP[xun_base]

    # Locate XunShou palace in 9-Palace LuoShu ring (Yang forwards, Yin backwards)
    step = h_idx // 10  # 0..5 for 戊己庚辛壬癸
    if dun_type == "阳遁":
        palace = ((ju_num - 1 + step) % 9) + 1
    else:
        palace = ((ju_num - 1 - step) % 9) + 1

    zhifu = QIMEN_STARS[palace]
    zhishi = QIMEN_GATES[palace]
    gate_score = GATE_SENTIMENT[zhishi]

    return {
        "term": current_term_name,
        "dun": dun_type,
        "yuan": yuan_name,
        "ju": ju_num,
        "label": f"{dun_type}{ju_num}局",
        "xunshou": xunshou,
        "void_branches": void_branches,
        "zhifu": zhifu,
        "zhishi": zhishi,
        "gate_score": gate_score,
    }


def compute_lichun_bazi(year: int) -> Dict[str, Any]:
    """Compute exact LiChun (立春) natal BaZi chart for annual macro outlook."""
    terms = get_solar_terms_in_range(
        datetime(year, 1, 15, tzinfo=timezone.utc),
        datetime(year, 2, 20, tzinfo=timezone.utc),
    )
    lichun = next((t for t in terms if t["name"] == "立春" and t["utc"].startswith(str(year))), None)
    if not lichun:
        dt_cst = datetime(year, 2, 4, 12, 0, 0, tzinfo=CST)
    else:
        dt_cst = datetime.fromisoformat(lichun["utc"]).astimezone(CST) + timedelta(minutes=1)
    solar = Solar.fromYmdHms(
        dt_cst.year, dt_cst.month, dt_cst.day, dt_cst.hour, dt_cst.minute, dt_cst.second
    )
    lunar = solar.getLunar()
    pillars = [
        lunar.getYearInGanZhiExact(),
        lunar.getMonthInGanZhiExact(),
        lunar.getDayInGanZhiExact(),
        lunar.getTimeInGanZhi(),
    ]
    wuxing_counts = {"木": 0, "火": 0, "土": 0, "金": 0, "水": 0}
    for p in pillars:
        wuxing_counts[GAN_WUXING[p[0]]] += 1
        wuxing_counts[ZHI_WUXING[p[1]]] += 1
    dominant = max(wuxing_counts, key=lambda k: wuxing_counts[k])
    return {
        "year": year,
        "lichun_cst": dt_cst.strftime("%Y-%m-%d %H:%M"),
        "pillars": pillars,
        "bazi_str": " ".join(pillars),
        "wuxing_counts": wuxing_counts,
        "dominant_element": dominant,
    }


def compute_eastern_day(
    target_date: date,
    all_terms: List[Dict[str, Any]],
    ref_tz: ZoneInfo,
) -> Dict[str, Any]:
    """Compute complete Eastern calendar metrics for a given trading/calendar date.

    Evaluated at US market open (09:30 America/New_York -> converted to Asia/Shanghai)
    so Solar Term boundaries reflect exact active trading-session GanZhi.
    """
    ny_tz = ZoneInfo("America/New_York")
    dt_ny = datetime(target_date.year, target_date.month, target_date.day, 9, 30, 0, tzinfo=ny_tz)
    dt_utc = dt_ny.astimezone(timezone.utc)
    dt_cst = dt_utc.astimezone(CST)

    solar = Solar.fromYmdHms(
        dt_cst.year, dt_cst.month, dt_cst.day, dt_cst.hour, dt_cst.minute, dt_cst.second
    )
    lunar = solar.getLunar()

    year_gz = lunar.getYearInGanZhiExact()
    month_gz = lunar.getMonthInGanZhiExact()
    day_gz = lunar.getDayInGanZhiExact()
    time_gz = lunar.getTimeInGanZhi()

    year_zhi, month_zhi, day_zhi = year_gz[1], month_gz[1], day_gz[1]
    year_gan, month_gan, day_gan = year_gz[0], month_gz[0], day_gz[0]

    # Exact current & nearest solar term
    active_term = None
    nearest_term = None
    min_abs_days = 999.0
    for t in all_terms:
        t_utc = datetime.fromisoformat(t["utc"])
        delta_days = (dt_utc - t_utc).total_seconds() / 86400.0
        if delta_days >= 0:
            active_term = t
        if abs(delta_days) < min_abs_days:
            min_abs_days = abs(delta_days)
            nearest_term = {
                **t,
                "delta_days": round(delta_days, 2),
                "abs_days": round(abs(delta_days), 2),
            }

    current_term_name = active_term["name"] if active_term else "冬至"

    # 12 JianChu & 28 Xiu
    jianchu = lunar.getZhiXing()
    jc_bias, jc_vol, jc_tag = JIANCHU_SCORES.get(jianchu, (0.0, 0.0, jianchu))
    xiu = lunar.getXiu()
    xiu_luck = lunar.getXiuLuck()  # 吉 or 凶
    xiu_elem = lunar.getZheng()

    # 12 Sovereign Hexagram
    hexagram = MONTH_HEXAGRAM.get(month_zhi, MONTH_HEXAGRAM["子"])

    # Qimen Dunjia
    qimen = compute_qimen_params(day_gz, time_gz, current_term_name)

    # Clash / Combine / Break detection
    is_month_break = SIX_CLASH.get(day_zhi) == month_zhi  # 月破
    is_year_break = SIX_CLASH.get(day_zhi) == year_zhi    # 岁破
    is_month_combine = SIX_COMBINE.get(day_zhi) == month_zhi
    is_year_combine = SIX_COMBINE.get(day_zhi) == year_zhi
    is_three_harmony = any(
        {day_zhi, month_zhi}.issubset(g) and day_zhi != month_zhi
        for g in THREE_HARMONY_GROUPS
    )

    clash_flags: List[str] = []
    if is_year_break:
        clash_flags.append("岁破")
    if is_month_break:
        clash_flags.append("月破")
    if jianchu == "破" and not is_month_break:
        clash_flags.append("破日")
    if is_month_combine:
        clash_flags.append("月合")
    if is_year_combine:
        clash_flags.append("岁合")
    if is_three_harmony:
        clash_flags.append("三合")

    return {
        "date": target_date.isoformat(),
        "eval_utc": dt_utc.isoformat(),
        "eval_local": dt_utc.astimezone(ref_tz).strftime("%Y-%m-%d %H:%M %Z"),
        "period_yun": get_period_info(target_date.year),
        "ganzhi": {
            "year": year_gz,
            "month": month_gz,
            "day": day_gz,
            "hour": time_gz,
            "year_elements": [GAN_WUXING[year_gan], ZHI_WUXING[year_zhi]],
            "month_elements": [GAN_WUXING[month_gan], ZHI_WUXING[month_zhi]],
            "day_elements": [GAN_WUXING[day_gan], ZHI_WUXING[day_zhi]],
        },
        "solar_term": {
            "active": current_term_name,
            "nearest": nearest_term,
            "in_turning_window": bool(nearest_term and nearest_term["abs_days"] <= 2.0),
            "is_exact_day": bool(nearest_term and nearest_term["abs_days"] <= 0.65),
        },
        "jianchu": {
            "name": jianchu,
            "bias": jc_bias,
            "vol": jc_vol,
            "tag": jc_tag,
        },
        "xiu": {
            "name": xiu,
            "luck": xiu_luck,
            "element": xiu_elem,
            "bias": 0.40 if xiu_luck == "吉" else -0.45,
        },
        "hexagram": hexagram,
        "qimen": qimen,
        "relations": {
            "is_year_break": is_year_break,
            "is_month_break": is_month_break,
            "is_month_combine": is_month_combine,
            "is_year_combine": is_year_combine,
            "is_three_harmony": is_three_harmony,
            "flags": clash_flags,
        },
    }


def collect_eastern_series(
    dates: List[date],
    ref_tz: ZoneInfo,
) -> Dict[str, Any]:
    """Collect Eastern calendar data for an entire list of target dates."""
    if not dates:
        raise ValueError("dates list cannot be empty")
    start_utc = datetime(dates[0].year, dates[0].month, dates[0].day, tzinfo=timezone.utc)
    end_utc = datetime(dates[-1].year, dates[-1].month, dates[-1].day, 23, 59, tzinfo=timezone.utc)
    all_terms = get_solar_terms_in_range(start_utc, end_utc)
    lichun_bazi = compute_lichun_bazi(dates[0].year)
    days = [compute_eastern_day(d, all_terms, ref_tz) for d in dates]
    return {
        "source": "lunar-python",
        "lichun_bazi": lichun_bazi,
        "solar_terms": all_terms,
        "days": days,
    }
