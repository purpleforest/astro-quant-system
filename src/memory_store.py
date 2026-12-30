"""Persistent Memory Store: weights.json, learned_rules.json, prediction snapshots, and review_log.jsonl."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from config.assets import ASSETS, FACTOR_KEYS


WEIGHT_MIN = 0.1
WEIGHT_MAX = 2.5


class MemoryStore:
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.memory_dir = base_dir / "memory"
        self.predictions_dir = self.memory_dir / "predictions"
        self.weights_path = self.memory_dir / "weights.json"
        self.rules_path = self.memory_dir / "learned_rules.json"
        self.review_log_path = self.memory_dir / "review_log.jsonl"
        self.data_dir = base_dir / "data"
        self.outputs_dir = base_dir / "outputs"

        for d in (self.memory_dir, self.predictions_dir, self.data_dir, self.outputs_dir):
            d.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def default_weights() -> Dict[str, Any]:
        assets_w = {}
        for asset in ASSETS:
            assets_w[asset.symbol] = {k: 1.0 for k in FACTOR_KEYS}
        return {
            "version": 1,
            "updated_utc": datetime.now(timezone.utc).isoformat(),
            "learning_rate": 0.05,
            "bounds": [WEIGHT_MIN, WEIGHT_MAX],
            "review_count": 0,
            "assets": assets_w,
        }

    @staticmethod
    def normalize_asset_weights(raw_w: Dict[str, float]) -> Dict[str, float]:
        """Clamp to [0.1, 2.5] and normalize mean to 1.0 without violating bounds."""
        clamped = {
            k: max(WEIGHT_MIN, min(WEIGHT_MAX, float(raw_w.get(k, 1.0))))
            for k in FACTOR_KEYS
        }
        # Iterative clamp + mean-1 normalization
        for _ in range(5):
            mean_v = sum(clamped.values()) / len(clamped)
            if mean_v <= 0:
                return {k: 1.0 for k in FACTOR_KEYS}
            clamped = {
                k: max(WEIGHT_MIN, min(WEIGHT_MAX, v / mean_v))
                for k, v in clamped.items()
            }
        return {k: round(v, 4) for k, v in clamped.items()}

    def load_weights(self) -> Dict[str, Any]:
        if not self.weights_path.exists():
            data = self.default_weights()
            self.save_weights(data)
            return data
        with self.weights_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        # Ensure all configured assets & factor keys exist
        assets_w = data.setdefault("assets", {})
        for asset in ASSETS:
            w = assets_w.get(asset.symbol, {})
            assets_w[asset.symbol] = self.normalize_asset_weights(w)
        return data

    def save_weights(self, data: Dict[str, Any]) -> None:
        data["updated_utc"] = datetime.now(timezone.utc).isoformat()
        for sym, w in data.get("assets", {}).items():
            data["assets"][sym] = self.normalize_asset_weights(w)
        with self.weights_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @staticmethod
    def default_rules() -> Dict[str, Any]:
        return {
            "version": 1,
            "updated_utc": datetime.now(timezone.utc).isoformat(),
            "rules": [
                {
                    "id": "seed_btc_merc_high52w",
                    "asset": "BTC-USD",
                    "condition_key": "inner_station_high_52w",
                    "condition": "内行星逆行停滞且52周高位",
                    "trend_delta": -0.6,
                    "vol_delta": 1,
                    "adjustment": "波动+1, 方向反身下调",
                    "confidence": 0.60,
                    "source": "baseline_prior",
                },
                {
                    "id": "seed_ndx_voc_filter",
                    "asset": "^NDX",
                    "condition_key": "long_voc_session",
                    "condition": "盘中月亮空亡超过3小时",
                    "trend_delta": 0.0,
                    "trend_scale": 0.70,
                    "vol_delta": 0,
                    "adjustment": "趋势衰减30%, 防假突破",
                    "confidence": 0.65,
                    "source": "baseline_prior",
                },
            ],
        }

    def load_rules(self) -> Dict[str, Any]:
        if not self.rules_path.exists():
            data = self.default_rules()
            self.save_rules(data)
            return data
        with self.rules_path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def save_rules(self, data: Dict[str, Any]) -> None:
        data["updated_utc"] = datetime.now(timezone.utc).isoformat()
        with self.rules_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def save_prediction(self, period_type: str, target_date_str: str, snapshot: Dict[str, Any]) -> Path:
        ymd = target_date_str.replace("-", "")
        path = self.predictions_dir / f"{period_type}_{ymd}.json"
        with path.open("w", encoding="utf-8") as f:
            json.dump(snapshot, f, ensure_ascii=False, indent=2)
        return path

    def load_predictions(self, period_types: List[str], start_ymd: str, end_ymd: str) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for path in sorted(self.predictions_dir.glob("*.json")):
            stem = path.stem  # e.g. daily_20261230
            parts = stem.split("_", 1)
            if len(parts) != 2:
                continue
            ptype, ymd = parts
            if ptype not in period_types:
                continue
            if start_ymd <= ymd <= end_ymd:
                with path.open("r", encoding="utf-8") as f:
                    results.append(json.load(f))
        return results

    def save_raw_data(self, tag: str, payload: Dict[str, Any]) -> Path:
        path = self.data_dir / f"{tag}.json"
        with path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return path

    def append_review_log(self, entry: Dict[str, Any]) -> None:
        with self.review_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
