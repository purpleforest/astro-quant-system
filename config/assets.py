"""Asset gene anchors: WuXing elements, planetary rulers, and natal chart timestamps."""

from dataclasses import dataclass, field
from typing import List, Dict


@dataclass(frozen=True)
class NatalChartSpec:
    label: str
    utc_iso: str  # YYYY-MM-DDTHH:MM:SSZ
    weight: float = 1.0


@dataclass(frozen=True)
class AssetSpec:
    symbol: str
    name_zh: str
    short_code: str
    wuxing: List[str]  # Primary element first
    wuxing_weights: Dict[str, float]
    rulers: List[str]  # Western planetary rulers
    natal_charts: List[NatalChartSpec]
    period9_bias: float = 0.0  # Structural bias under Nine Purple Fire Period (2024-2043)
    asset_class: str = "equity"
    ccxt_symbol: str = ""  # Optional fallback for crypto


ASSETS: List[AssetSpec] = [
    AssetSpec(
        symbol="^GSPC",
        name_zh="标普500",
        short_code="SPX",
        wuxing=["土", "金"],
        wuxing_weights={"土": 0.6, "金": 0.4},
        rulers=["Sun", "Jupiter", "Saturn"],
        natal_charts=[
            NatalChartSpec(label="NYSE 1792", utc_iso="1792-05-17T14:30:00Z", weight=0.45),
            NatalChartSpec(label="SP500 1957", utc_iso="1957-03-04T15:00:00Z", weight=0.55),
        ],
        period9_bias=0.25,  # Fire generates Earth (火生土)
        asset_class="equity",
    ),
    AssetSpec(
        symbol="^NDX",
        name_zh="纳斯达克",
        short_code="NDX",
        wuxing=["火", "木"],
        wuxing_weights={"火": 0.65, "木": 0.35},
        rulers=["Uranus", "Mercury"],
        natal_charts=[
            NatalChartSpec(label="NASDAQ 1971", utc_iso="1971-02-08T15:00:00Z", weight=1.0),
        ],
        period9_bias=0.55,  # Nine Purple Fire main tailwind (九紫离火运主运)
        asset_class="equity",
    ),
    AssetSpec(
        symbol="GC=F",
        name_zh="黄金",
        short_code="GOLD",
        wuxing=["金"],
        wuxing_weights={"金": 1.0},
        rulers=["Sun", "Venus", "Saturn"],
        natal_charts=[
            NatalChartSpec(label="London Fix 1919", utc_iso="1919-09-12T10:00:00Z", weight=0.4),
            NatalChartSpec(label="Nixon 1971", utc_iso="1971-08-15T23:00:00Z", weight=0.6),
        ],
        period9_bias=-0.10,  # Fire tempers Metal -> high volatility / safe-haven spikes
        asset_class="commodity",
    ),
    AssetSpec(
        symbol="BTC-USD",
        name_zh="比特币",
        short_code="BTC",
        wuxing=["火", "水", "金"],
        wuxing_weights={"火": 0.45, "水": 0.30, "金": 0.25},
        rulers=["Uranus", "Pluto", "Neptune"],
        natal_charts=[
            NatalChartSpec(label="Genesis 2009", utc_iso="2009-01-03T18:15:05Z", weight=1.0),
        ],
        period9_bias=0.40,  # Digital Fire / Uranus-Pluto Period 9 resonance
        asset_class="crypto",
        ccxt_symbol="BTC/USDT",
    ),
    AssetSpec(
        symbol="CL=F",
        name_zh="WTI原油",
        short_code="WTI",
        wuxing=["水", "火"],
        wuxing_weights={"水": 0.55, "火": 0.45},
        rulers=["Neptune", "Mars", "Pluto"],
        natal_charts=[
            NatalChartSpec(label="NYMEX 1983", utc_iso="1983-03-30T14:30:00Z", weight=1.0),
        ],
        period9_bias=0.05,  # Water-Fire clash -> geopolitical volatility spikes
        asset_class="commodity",
    ),
]

ASSET_MAP: Dict[str, AssetSpec] = {a.symbol: a for a in ASSETS}

FACTOR_KEYS: List[str] = [
    "east_wuxing_flow",
    "east_solar_term",
    "east_clash_break",
    "east_hexagram_xiu",
    "east_qimen",
    "west_outer_aspect",
    "west_inner_station",
    "west_lunation_eclipse",
    "west_moon_voc",
    "west_natal_transit",
]

FACTOR_LABELS_ZH: Dict[str, str] = {
    "east_wuxing_flow": "东方·五行干支",
    "east_solar_term": "东方·节气交替",
    "east_clash_break": "东方·冲合破日",
    "east_hexagram_xiu": "东方·卦象星宿",
    "east_qimen": "东方·奇门遁甲",
    "west_outer_aspect": "西方·外星大相",
    "west_inner_station": "西方·内星逆停",
    "west_lunation_eclipse": "西方·日月食朔望",
    "west_moon_voc": "西方·月相空亡",
    "west_natal_transit": "西方·本命过境",
}
