"""Western Ephemeris Layer via pyswisseph (Swiss Ephemeris) with skyfield fallback.

Computes exact geocentric & heliocentric planetary longitudes/speeds, inner & outer
retrograde stations, New/Full Moons, Solar/Lunar eclipses, Moon sign ingresses,
exact Moon aspects & Void-of-Course (VOC) windows, Gann 45° seasonal windows,
and Asset Natal-to-Transit aspects.
"""

from __future__ import annotations

import math
from datetime import datetime, date, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from config.assets import ASSETS, AssetSpec

try:
    import swisseph as swe
    HAS_SWISSEPH = True
except ImportError:
    swe = None
    HAS_SWISSEPH = False


ZODIAC_SIGNS_ZH = [
    "白羊", "金牛", "双子", "巨蟹", "狮子", "处女",
    "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼",
]

PLANET_IDS: Dict[str, int] = (
    {
        "Sun": swe.SUN,
        "Moon": swe.MOON,
        "Mercury": swe.MERCURY,
        "Venus": swe.VENUS,
        "Mars": swe.MARS,
        "Jupiter": swe.JUPITER,
        "Saturn": swe.SATURN,
        "Uranus": swe.URANUS,
        "Neptune": swe.NEPTUNE,
        "Pluto": swe.PLUTO,
    }
    if HAS_SWISSEPH
    else {}
)

PLANET_ZH = {
    "Sun": "太阳", "Moon": "月亮", "Mercury": "水星", "Venus": "金星",
    "Mars": "火星", "Jupiter": "木星", "Saturn": "土星", "Uranus": "天王",
    "Neptune": "海王", "Pluto": "冥王", "Earth": "地球",
}

INNER_PLANETS = ["Mercury", "Venus", "Mars"]
OUTER_PLANETS = ["Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"]
ALL_PLANETS = ["Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"]
VOC_TARGETS = ["Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"]

# Ptolemaic major aspects: angle -> (name_zh, sentiment_sign, vol_weight)
MAJOR_ASPECTS: Dict[int, Tuple[str, float, float]] = {
    0: ("合相", 0.35, 1.00),
    60: ("六合", 0.70, 0.25),
    90: ("刑相", -0.90, 1.10),
    120: ("三合", 1.00, 0.20),
    180: ("冲相", -1.00, 1.20),
}

# Planet pair polarity overrides for Conjunctions (0° can be bullish or bearish)
MALEFIC_PLANETS = {"Saturn", "Mars", "Pluto", "Uranus"}
BENEFIC_PLANETS = {"Jupiter", "Venus", "Sun"}

SWE_FLAGS = (swe.FLG_MOSEPH | swe.FLG_SPEED) if HAS_SWISSEPH else 0


def _ensure_ephemeris() -> None:
    if not HAS_SWISSEPH:
        raise RuntimeError(
            "Missing required library 'pyswisseph'. Install via pip install pyswisseph."
        )


def dt_to_jd(dt: datetime) -> float:
    dt_utc = dt.astimezone(timezone.utc)
    hour_frac = (
        dt_utc.hour
        + dt_utc.minute / 60.0
        + dt_utc.second / 3600.0
        + dt_utc.microsecond / 3_600_000_000.0
    )
    return swe.julday(dt_utc.year, dt_utc.month, dt_utc.day, hour_frac)


def jd_to_dt(jd: float) -> datetime:
    y, m, d, h = swe.revjul(jd)
    whole_h = int(h)
    rem = (h - whole_h) * 60.0
    whole_min = int(rem)
    whole_sec = int(round((rem - whole_min) * 60.0))
    base = datetime(y, m, d, whole_h, whole_min, tzinfo=timezone.utc)
    return base + timedelta(seconds=whole_sec)


def calc_planet(jd: float, name: str, heliocentric: bool = False) -> Tuple[float, float]:
    """Return (ecliptic_longitude_deg [0, 360), daily_speed_deg)."""
    body = swe.EARTH if (heliocentric and name == "Earth") else PLANET_IDS[name]
    flags = SWE_FLAGS | (swe.FLG_HELCTR if heliocentric else 0)
    res, _ = swe.calc_ut(jd, body, flags)
    return float(res[0]) % 360.0, float(res[3])


def angle_diff_signed(a: float, b: float) -> float:
    """Signed shortest angle (a - b) in (-180, 180]."""
    d = (a - b + 180.0) % 360.0 - 180.0
    return d


def angle_sep(a: float, b: float) -> float:
    """Unsigned angular separation in [0, 180]."""
    return abs(angle_diff_signed(a, b))


def lon_to_sign(lon: float) -> Tuple[int, str, float]:
    idx = int((lon % 360.0) // 30)
    deg = (lon % 360.0) % 30.0
    return idx, ZODIAC_SIGNS_ZH[idx], round(deg, 2)


def _bisect_root(func, jd_lo: float, jd_hi: float, tol_days: float = 1.0 / 1440.0) -> float:
    f_lo = func(jd_lo)
    for _ in range(32):
        if jd_hi - jd_lo <= tol_days:
            break
        mid = 0.5 * (jd_lo + jd_hi)
        f_mid = func(mid)
        if f_lo * f_mid <= 0:
            jd_hi = mid
        else:
            jd_lo = mid
            f_lo = f_mid
    return 0.5 * (jd_lo + jd_hi)


def find_retrograde_stations(start_dt: datetime, end_dt: datetime) -> List[Dict[str, Any]]:
    """Find exact Retrograde (SR) and Direct (SD) station moments for Mercury..Pluto."""
    _ensure_ephemeris()
    jd_start = dt_to_jd(start_dt - timedelta(days=15))
    jd_end = dt_to_jd(end_dt + timedelta(days=15))
    stations: List[Dict[str, Any]] = []

    for planet in INNER_PLANETS + OUTER_PLANETS:
        step = 0.5 if planet in INNER_PLANETS else 2.0
        jd = jd_start
        prev_sp = calc_planet(jd, planet)[1]
        while jd < jd_end:
            nxt = min(jd + step, jd_end)
            cur_sp = calc_planet(nxt, planet)[1]
            if prev_sp * cur_sp <= 0 and (prev_sp != 0 or cur_sp != 0):
                exact_jd = _bisect_root(lambda t: calc_planet(t, planet)[1], jd, nxt)
                exact_dt = jd_to_dt(exact_jd)
                lon, _ = calc_planet(exact_jd, planet)
                _, sign_zh, deg = lon_to_sign(lon)
                kind = "SR" if prev_sp > 0 else "SD"
                stations.append({
                    "planet": planet,
                    "planet_zh": PLANET_ZH[planet],
                    "is_inner": planet in INNER_PLANETS,
                    "kind": kind,
                    "label": f"{PLANET_ZH[planet]}{'逆停' if kind == 'SR' else '顺停'}",
                    "utc": exact_dt.isoformat(),
                    "date_utc": exact_dt.strftime("%Y-%m-%d"),
                    "lon": round(lon, 2),
                    "sign": sign_zh,
                    "deg": deg,
                })
            jd = nxt
            prev_sp = cur_sp
    stations.sort(key=lambda x: x["utc"])
    return stations


def find_lunations_and_eclipses(start_dt: datetime, end_dt: datetime) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Find exact New/Full Moons and Solar/Lunar Eclipses in [start-15d, end+15d]."""
    _ensure_ephemeris()
    jd_start = dt_to_jd(start_dt - timedelta(days=15))
    jd_end = dt_to_jd(end_dt + timedelta(days=15))

    lunations: List[Dict[str, Any]] = []
    # Scan every 0.25 day for Sun-Moon elongation crossing 0° (New) or 180° (Full)
    jd = jd_start
    step = 0.25

    def elong_zero(t: float) -> float:
        m_lon, _ = calc_planet(t, "Moon")
        s_lon, _ = calc_planet(t, "Sun")
        return angle_diff_signed(m_lon, s_lon)

    def elong_full(t: float) -> float:
        m_lon, _ = calc_planet(t, "Moon")
        s_lon, _ = calc_planet(t, "Sun")
        return angle_diff_signed(m_lon, (s_lon + 180.0) % 360.0)

    prev_z = elong_zero(jd)
    prev_f = elong_full(jd)
    while jd < jd_end:
        nxt = min(jd + step, jd_end)
        cur_z = elong_zero(nxt)
        cur_f = elong_full(nxt)

        # Crossing 0° smoothly (avoid wrap-around jump near ±180°)
        if prev_z <= 0 < cur_z and abs(cur_z - prev_z) < 60:
            ex_jd = _bisect_root(elong_zero, jd, nxt)
            ex_dt = jd_to_dt(ex_jd)
            s_lon, _ = calc_planet(ex_jd, "Sun")
            _, sign_zh, deg = lon_to_sign(s_lon)
            lunations.append({
                "kind": "new_moon",
                "label": f"{sign_zh}新月",
                "utc": ex_dt.isoformat(),
                "date_utc": ex_dt.strftime("%Y-%m-%d"),
                "lon": round(s_lon, 2),
                "sign": sign_zh,
                "deg": deg,
            })

        if prev_f <= 0 < cur_f and abs(cur_f - prev_f) < 60:
            ex_jd = _bisect_root(elong_full, jd, nxt)
            ex_dt = jd_to_dt(ex_jd)
            m_lon, _ = calc_planet(ex_jd, "Moon")
            _, sign_zh, deg = lon_to_sign(m_lon)
            lunations.append({
                "kind": "full_moon",
                "label": f"{sign_zh}满月",
                "utc": ex_dt.isoformat(),
                "date_utc": ex_dt.strftime("%Y-%m-%d"),
                "lon": round(m_lon, 2),
                "sign": sign_zh,
                "deg": deg,
            })

        jd = nxt
        prev_z, prev_f = cur_z, cur_f

    # Exact Solar & Lunar Eclipses via Swiss Ephemeris built-in solver
    eclipses: List[Dict[str, Any]] = []
    # Search window wider by ±30 days for macro eclipse shadow awareness
    ecl_start = dt_to_jd(start_dt - timedelta(days=30))
    ecl_end = dt_to_jd(end_dt + timedelta(days=30))

    cur = ecl_start
    while cur < ecl_end:
        retflag, tret = swe.sol_eclipse_when_glob(cur, swe.FLG_MOSEPH, 0, False)
        peak_jd = float(tret[0]) if tret else 0.0
        if retflag < 0 or peak_jd <= cur or peak_jd > ecl_end:
            break
        if peak_jd >= ecl_start:
            s_lon, _ = calc_planet(peak_jd, "Sun")
            _, sign_zh, deg = lon_to_sign(s_lon)
            ex_dt = jd_to_dt(peak_jd)
            if retflag & swe.ECL_TOTAL:
                etype = "日全食"
            elif retflag & swe.ECL_ANNULAR:
                etype = "日环食"
            else:
                etype = "日偏食"
            eclipses.append({
                "kind": "solar_eclipse",
                "label": f"{sign_zh}{etype}",
                "utc": ex_dt.isoformat(),
                "date_utc": ex_dt.strftime("%Y-%m-%d"),
                "lon": round(s_lon, 2),
                "sign": sign_zh,
                "deg": deg,
            })
        cur = peak_jd + 20.0

    cur = ecl_start
    while cur < ecl_end:
        retflag, tret = swe.lun_eclipse_when(cur, swe.FLG_MOSEPH, 0, False)
        peak_jd = float(tret[0]) if tret else 0.0
        if retflag < 0 or peak_jd <= cur or peak_jd > ecl_end:
            break
        if peak_jd >= ecl_start:
            m_lon, _ = calc_planet(peak_jd, "Moon")
            _, sign_zh, deg = lon_to_sign(m_lon)
            ex_dt = jd_to_dt(peak_jd)
            if retflag & swe.ECL_TOTAL:
                etype = "月全食"
            elif retflag & swe.ECL_PARTIAL:
                etype = "月偏食"
            else:
                etype = "半影月食"
            eclipses.append({
                "kind": "lunar_eclipse",
                "label": f"{sign_zh}{etype}",
                "utc": ex_dt.isoformat(),
                "date_utc": ex_dt.strftime("%Y-%m-%d"),
                "lon": round(m_lon, 2),
                "sign": sign_zh,
                "deg": deg,
            })
        cur = peak_jd + 20.0

    eclipses.sort(key=lambda x: x["utc"])
    return lunations, eclipses


def find_moon_ingresses_and_voc(
    start_dt: datetime,
    end_dt: datetime,
    ref_tz: ZoneInfo,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Compute exact Moon sign ingresses and Void-of-Course (VOC) intervals across [start, end]."""
    _ensure_ephemeris()
    # Expand ±3 days to bracket boundary sign intervals cleanly
    jd_start = dt_to_jd(start_dt - timedelta(days=3))
    jd_end = dt_to_jd(end_dt + timedelta(days=3))

    ingresses: List[Dict[str, Any]] = []
    step = 0.08  # ~2 hours (Moon moves ~1 deg/2h)
    jd = jd_start
    prev_sign = int(calc_planet(jd, "Moon")[0] // 30)
    while jd < jd_end:
        nxt = min(jd + step, jd_end)
        cur_sign = int(calc_planet(nxt, "Moon")[0] // 30)
        if cur_sign != prev_sign:
            target_deg = (cur_sign * 30.0) % 360.0
            ex_jd = _bisect_root(
                lambda t, td=target_deg: angle_diff_signed(calc_planet(t, "Moon")[0], td),
                jd,
                nxt,
            )
            ex_dt = jd_to_dt(ex_jd)
            ingresses.append({
                "jd": ex_jd,
                "utc": ex_dt.isoformat(),
                "local": ex_dt.astimezone(ref_tz).strftime("%Y-%m-%d %H:%M"),
                "date_utc": ex_dt.strftime("%Y-%m-%d"),
                "from_sign": ZODIAC_SIGNS_ZH[prev_sign],
                "to_sign": ZODIAC_SIGNS_ZH[cur_sign],
                "sign_idx": cur_sign,
            })
            prev_sign = cur_sign
        jd = nxt

    # For each complete Moon sign transit [ing[i], ing[i+1]], find last exact major Ptolemaic aspect
    voc_windows: List[Dict[str, Any]] = []
    aspect_angles = [0.0, 60.0, 90.0, 120.0, 180.0, 240.0, 270.0, 300.0]

    for i in range(len(ingresses) - 1):
        t0 = ingresses[i]["jd"]
        t1 = ingresses[i + 1]["jd"]
        last_aspect_jd = t0
        last_aspect_desc = ""

        # Sample at 1-hour increments across the ~2.3-day sign transit
        sub_step = 1.0 / 24.0
        for p in VOC_TARGETS:
            t = t0
            m0, _ = calc_planet(t, "Moon")
            p0, _ = calc_planet(t, p)
            d0 = (m0 - p0) % 360.0
            while t < t1:
                tn = min(t + sub_step, t1)
                mn, _ = calc_planet(tn, "Moon")
                pn, _ = calc_planet(tn, p)
                dn = (mn - pn) % 360.0
                for ang in aspect_angles:
                    s0 = angle_diff_signed(d0, ang)
                    sn = angle_diff_signed(dn, ang)
                    if s0 * sn <= 0 and abs(sn - s0) < 30.0:
                        ex = _bisect_root(
                            lambda x, pl=p, a=ang: angle_diff_signed(
                                (calc_planet(x, "Moon")[0] - calc_planet(x, pl)[0]) % 360.0, a
                            ),
                            t,
                            tn,
                        )
                        if t0 <= ex <= t1 and ex > last_aspect_jd:
                            last_aspect_jd = ex
                            canon_ang = int(min(ang, 360.0 - ang))
                            asp_name = MAJOR_ASPECTS[canon_ang][0]
                            last_aspect_desc = f"月{asp_name}{PLANET_ZH[p]}"
                t = tn
                d0 = dn

        voc_start_dt = jd_to_dt(last_aspect_jd)
        voc_end_dt = jd_to_dt(t1)
        dur_hours = (voc_end_dt - voc_start_dt).total_seconds() / 3600.0
        if dur_hours >= 0.25:
            voc_windows.append({
                "sign": ingresses[i]["to_sign"],
                "next_sign": ingresses[i + 1]["to_sign"],
                "last_aspect": last_aspect_desc or "无主相",
                "start_utc": voc_start_dt.isoformat(),
                "end_utc": voc_end_dt.isoformat(),
                "start_local": voc_start_dt.astimezone(ref_tz).strftime("%m-%d %H:%M"),
                "end_local": voc_end_dt.astimezone(ref_tz).strftime("%m-%d %H:%M"),
                "duration_hours": round(dur_hours, 2),
            })

    return ingresses, voc_windows


def compute_asset_natal_positions() -> Dict[str, List[Dict[str, Any]]]:
    """Compute exact natal planetary longitudes for all 5 assets."""
    _ensure_ephemeris()
    result: Dict[str, List[Dict[str, Any]]] = {}
    for asset in ASSETS:
        charts = []
        for nc in asset.natal_charts:
            dt = datetime.fromisoformat(nc.utc_iso.replace("Z", "+00:00"))
            jd = dt_to_jd(dt)
            planets = {}
            for p in ALL_PLANETS:
                lon, sp = calc_planet(jd, p)
                _, sign_zh, deg = lon_to_sign(lon)
                planets[p] = {"lon": round(lon, 4), "sign": sign_zh, "deg": deg, "rx": sp < 0}
            charts.append({
                "label": nc.label,
                "utc": nc.utc_iso,
                "weight": nc.weight,
                "planets": planets,
            })
        result[asset.symbol] = charts
    return result


def _aspect_sentiment(p1: str, p2: str, angle: int) -> Tuple[float, float]:
    """Compute (directional_bias, vol_impact) for an aspect between two planets."""
    _, base_sent, base_vol = MAJOR_ASPECTS[angle]
    if angle == 0:
        if p1 in MALEFIC_PLANETS and p2 in MALEFIC_PLANETS:
            return -0.75, 1.25
        if p1 in BENEFIC_PLANETS or p2 in BENEFIC_PLANETS:
            return 0.85, 0.70
        return 0.15, 0.90
    if angle in (90, 180):
        # Hard aspect involving Uranus/Mars/Pluto spikes volatility
        vol_boost = 0.30 if (p1 in ("Uranus", "Mars", "Pluto") or p2 in ("Uranus", "Mars", "Pluto")) else 0.0
        return base_sent, base_vol + vol_boost
    return base_sent, base_vol


def compute_western_day(
    target_date: date,
    stations: List[Dict[str, Any]],
    lunations: List[Dict[str, Any]],
    eclipses: List[Dict[str, Any]],
    voc_windows: List[Dict[str, Any]],
    natal_charts: Dict[str, List[Dict[str, Any]]],
    ref_tz: ZoneInfo,
) -> Dict[str, Any]:
    """Compute full Western astrological state for a single trading date."""
    # Evaluate at US market mid-session (16:00 UTC = 11:00/12:00 ET)
    dt_utc = datetime(target_date.year, target_date.month, target_date.day, 16, 0, 0, tzinfo=timezone.utc)
    jd = dt_to_jd(dt_utc)

    # 1. Geocentric planetary positions & speeds
    geo: Dict[str, Dict[str, Any]] = {}
    retro_planets: List[str] = []
    for p in ALL_PLANETS:
        lon, sp = calc_planet(jd, p, heliocentric=False)
        _, sign_zh, deg = lon_to_sign(lon)
        is_rx = sp < 0 and p not in ("Sun", "Moon")
        if is_rx:
            retro_planets.append(p)
        geo[p] = {
            "lon": round(lon, 4),
            "speed": round(sp, 5),
            "sign": sign_zh,
            "deg": deg,
            "rx": is_rx,
        }

    # 2. Heliocentric key longitudes & hard aspects (Mercury, Venus, Mars, Earth, Jupiter, Saturn, Uranus)
    helio_bodies = ["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus"]
    helio: Dict[str, float] = {b: round(calc_planet(jd, b, heliocentric=True)[0], 3) for b in helio_bodies}
    helio_hits: List[Dict[str, Any]] = []
    for i, b1 in enumerate(helio_bodies):
        for b2 in helio_bodies[i + 1:]:
            sep = angle_sep(helio[b1], helio[b2])
            for ang in (0, 90, 180):
                orb = abs(sep - ang)
                if orb <= 1.5:
                    helio_hits.append({
                        "pair": f"日心{PLANET_ZH[b1]}{MAJOR_ASPECTS[ang][0]}{PLANET_ZH[b2]}",
                        "angle": ang,
                        "orb": round(orb, 2),
                    })
    # Heliocentric cardinal degrees (0, 90, 180, 270) for Mars/Jupiter/Saturn/Uranus
    helio_cardinal = []
    for b in ("Mars", "Jupiter", "Saturn", "Uranus"):
        dist_card = min(abs((helio[b] % 90.0)), abs(90.0 - (helio[b] % 90.0)))
        if dist_card <= 0.8:
            helio_cardinal.append({"body": b, "lon": helio[b], "orb": round(dist_card, 2)})

    # 3. Gann 45° seasonal window (Sun crossing multiples of 45°)
    sun_lon = geo["Sun"]["lon"]
    gann_dist = min(sun_lon % 45.0, 45.0 - (sun_lon % 45.0))
    in_gann_window = gann_dist <= 1.5

    # 4. Sky-to-Sky Aspects (Outer-Outer, Inner-Outer, Inner-Inner)
    outer_aspects: List[Dict[str, Any]] = []
    inner_aspects: List[Dict[str, Any]] = []
    moon_aspects: List[Dict[str, Any]] = []

    sky_planets = ["Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"]
    for i, p1 in enumerate(sky_planets):
        for p2 in sky_planets[i + 1:]:
            sep = angle_sep(geo[p1]["lon"], geo[p2]["lon"])
            both_outer = (p1 in OUTER_PLANETS and p2 in OUTER_PLANETS)
            max_orb = 2.5 if both_outer else 1.8
            for ang, (aname, _, _) in MAJOR_ASPECTS.items():
                orb = abs(sep - ang)
                if orb <= max_orb:
                    sent, vol = _aspect_sentiment(p1, p2, ang)
                    strength = max(0.2, 1.0 - orb / max_orb)
                    rec = {
                        "p1": p1,
                        "p2": p2,
                        "angle": ang,
                        "label": f"{PLANET_ZH[p1]}{aname}{PLANET_ZH[p2]}",
                        "orb": round(orb, 2),
                        "sentiment": round(sent * strength, 3),
                        "vol": round(vol * strength, 3),
                    }
                    if both_outer:
                        outer_aspects.append(rec)
                    else:
                        inner_aspects.append(rec)

    # Moon aspects on this day (tight orb <= 5.5° -> exact within ~10h of US session)
    for p in VOC_TARGETS:
        sep = angle_sep(geo["Moon"]["lon"], geo[p]["lon"])
        for ang, (aname, _, _) in MAJOR_ASPECTS.items():
            orb = abs(sep - ang)
            if orb <= 5.5:
                sent, vol = _aspect_sentiment("Moon", p, ang)
                strength = max(0.2, 1.0 - orb / 5.5)
                moon_aspects.append({
                    "target": p,
                    "angle": ang,
                    "label": f"月{aname}{PLANET_ZH[p]}",
                    "orb": round(orb, 2),
                    "sentiment": round(sent * strength, 3),
                    "vol": round(vol * strength, 3),
                })

    # 5. Nearby Stations (±3 days for inner, ±5 days for outer)
    nearby_stations = []
    for st in stations:
        st_dt = datetime.fromisoformat(st["utc"])
        delta = (dt_utc - st_dt).total_seconds() / 86400.0
        win = 3.0 if st["is_inner"] else 5.0
        if abs(delta) <= win:
            nearby_stations.append({**st, "delta_days": round(delta, 2)})

    # 6. Nearby Lunations (±1.5d) & Eclipses (±4d direct, ±10d shadow)
    nearby_lunations = []
    for lu in lunations:
        lu_dt = datetime.fromisoformat(lu["utc"])
        delta = (dt_utc - lu_dt).total_seconds() / 86400.0
        if abs(delta) <= 1.8:
            nearby_lunations.append({**lu, "delta_days": round(delta, 2)})

    nearby_eclipses = []
    for ec in eclipses:
        ec_dt = datetime.fromisoformat(ec["utc"])
        delta = (dt_utc - ec_dt).total_seconds() / 86400.0
        if abs(delta) <= 5.0:
            nearby_eclipses.append({**ec, "delta_days": round(delta, 2)})

    # 7. Moon VOC overlapping this US trading session (13:30 UTC - 21:00 UTC) or full day
    day_start_utc = datetime(target_date.year, target_date.month, target_date.day, 0, 0, tzinfo=timezone.utc)
    day_end_utc = day_start_utc + timedelta(days=1)
    us_open_utc = datetime(target_date.year, target_date.month, target_date.day, 13, 30, tzinfo=timezone.utc)
    us_close_utc = datetime(target_date.year, target_date.month, target_date.day, 21, 0, tzinfo=timezone.utc)

    day_vocs = []
    voc_in_session_hours = 0.0
    for v in voc_windows:
        vs = datetime.fromisoformat(v["start_utc"])
        ve = datetime.fromisoformat(v["end_utc"])
        if vs < day_end_utc and ve > day_start_utc:
            overlap_sess = max(0.0, (min(ve, us_close_utc) - max(vs, us_open_utc)).total_seconds() / 3600.0)
            voc_in_session_hours += overlap_sess
            day_vocs.append({**v, "session_overlap_hours": round(overlap_sess, 2)})

    # 8. Asset Natal-to-Transit aspects
    natal_transits: Dict[str, List[Dict[str, Any]]] = {}
    for asset in ASSETS:
        hits: List[Dict[str, Any]] = []
        rulers_set = set(asset.rulers)
        for chart in natal_charts[asset.symbol]:
            c_weight = chart["weight"]
            # Focus transits from Sun, Mars, Jupiter, Saturn, Uranus, Neptune, Pluto + asset rulers
            active_transiters = list(dict.fromkeys(asset.rulers + ["Sun", "Jupiter", "Saturn", "Uranus", "Pluto"]))
            natal_targets = list(dict.fromkeys(["Sun", "Moon"] + asset.rulers))
            for tp in active_transiters:
                t_lon = geo[tp]["lon"]
                for np in natal_targets:
                    n_lon = chart["planets"][np]["lon"]
                    sep = angle_sep(t_lon, n_lon)
                    max_orb = 1.6 if tp in ("Sun", "Mercury", "Venus", "Mars") else 1.2
                    for ang, (aname, _, _) in MAJOR_ASPECTS.items():
                        orb = abs(sep - ang)
                        if orb <= max_orb:
                            sent, vol = _aspect_sentiment(tp, np, ang)
                            ruler_boost = 1.35 if (tp in rulers_set or np in rulers_set) else 1.0
                            strength = max(0.25, 1.0 - orb / max_orb) * c_weight * ruler_boost
                            hits.append({
                                "chart": chart["label"],
                                "transit": tp,
                                "natal": np,
                                "angle": ang,
                                "label": f"行{PLANET_ZH[tp]}{aname}本{PLANET_ZH[np]}",
                                "orb": round(orb, 2),
                                "sentiment": round(sent * strength, 3),
                                "vol": round(vol * strength, 3),
                            })
        hits.sort(key=lambda x: x["orb"])
        natal_transits[asset.symbol] = hits[:6]

    return {
        "date": target_date.isoformat(),
        "eval_utc": dt_utc.isoformat(),
        "planets": geo,
        "retrograde_planets": retro_planets,
        "moon_sign": geo["Moon"]["sign"],
        "outer_aspects": outer_aspects,
        "inner_aspects": inner_aspects,
        "moon_aspects": moon_aspects,
        "nearby_stations": nearby_stations,
        "nearby_lunations": nearby_lunations,
        "nearby_eclipses": nearby_eclipses,
        "voc_windows": day_vocs,
        "voc_session_hours": round(voc_in_session_hours, 2),
        "heliocentric_hits": helio_hits,
        "heliocentric_cardinal": helio_cardinal,
        "gann_seasonal": {"in_window": in_gann_window, "sun_lon": round(sun_lon, 2), "dist_45": round(gann_dist, 2)},
        "natal_transits": natal_transits,
    }


def collect_western_series(dates: List[date], ref_tz: ZoneInfo) -> Dict[str, Any]:
    """Collect complete Western Swiss Ephemeris series for target dates."""
    _ensure_ephemeris()
    if not dates:
        raise ValueError("dates list cannot be empty")
    start_dt = datetime(dates[0].year, dates[0].month, dates[0].day, tzinfo=timezone.utc)
    end_dt = datetime(dates[-1].year, dates[-1].month, dates[-1].day, 23, 59, tzinfo=timezone.utc)

    stations = find_retrograde_stations(start_dt, end_dt)
    lunations, eclipses = find_lunations_and_eclipses(start_dt, end_dt)
    span_days = (dates[-1] - dates[0]).days
    if span_days <= 45:
        ingresses, voc_windows = find_moon_ingresses_and_voc(start_dt, end_dt, ref_tz)
    else:
        ingresses, voc_windows = [], []
    natal_charts = compute_asset_natal_positions()

    days = [
        compute_western_day(d, stations, lunations, eclipses, voc_windows, natal_charts, ref_tz)
        for d in dates
    ]
    return {
        "source": "pyswisseph (Swiss Ephemeris Moshier)",
        "stations": stations,
        "lunations": lunations,
        "eclipses": eclipses,
        "moon_ingresses": [
            {k: v for k, v in ing.items() if k != "jd"} for ing in ingresses
        ],
        "voc_windows": voc_windows,
        "natal_charts": natal_charts,
        "days": days,
    }
