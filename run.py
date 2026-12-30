#!/usr/bin/env python3
"""Unified CLI entrypoint for the Astro-Quant Financial Metaphysics & Cyclical System.

Usage:
  python run.py forecast --period daily [--date YYYY-MM-DD] [--notify]
  python run.py forecast --period weekly|monthly|yearly [--date YYYY-MM-DD] [--notify]
  python run.py review --type auto|weekly|monthly|yearly [--date YYYY-MM-DD] [--notify] [--force]
  python run.py check-tz-gate --target-hour 22 [--tz America/Vancouver]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from src.dashboard_renderer import (  # noqa: E402
    render_forecast_dashboard,
    render_portal_index,
    render_review_dashboard,
)
from src.eastern_calendar import collect_eastern_series  # noqa: E402
from src.market_data import (  # noqa: E402
    DataAcquisitionError,
    collect_market_data,
    is_last_us_trading_day_of_month,
    is_last_us_trading_day_of_week,
    is_last_us_trading_day_of_year,
)
from src.memory_store import MemoryStore  # noqa: E402
from src.notifier import (  # noqa: E402
    build_forecast_email_html,
    build_review_email_html,
    send_email_notification,
)
from src.reviewer import run_periodic_review  # noqa: E402
from src.scoring_engine import build_forecast_snapshot  # noqa: E402
from src.western_ephemeris import collect_western_series  # noqa: E402


def _horizon_dates(period: str, focus_date: date) -> List[date]:
    if period == "daily":
        # Focus date (e.g., tomorrow when run at 22:00 PT) + 14-day rolling turning-point view
        return [focus_date + timedelta(days=i) for i in range(14)]
    if period == "weekly":
        return [focus_date + timedelta(days=i) for i in range(7)]
    if period == "monthly":
        return [focus_date + timedelta(days=i) for i in range(30)]
    if period == "yearly":
        # Sample every 3 days across 365 days (122 points) for crisp full-year resolution
        return [focus_date + timedelta(days=i * 3) for i in range(122)]
    raise ValueError(f"Unsupported period: {period}")


def _default_focus_date(period: str, ref_tz: ZoneInfo) -> date:
    now_local = datetime.now(ref_tz)
    if period == "daily":
        # When triggered in evening (>= 18:00 local, e.g. 22:00 PT), analyze tomorrow's session
        return (now_local + timedelta(days=1)).date() if now_local.hour >= 18 else now_local.date()
    return now_local.date()


def cmd_forecast(args: argparse.Namespace, ref_tz: ZoneInfo) -> int:
    store = MemoryStore(BASE_DIR)
    focus_d = date.fromisoformat(args.date) if args.date else _default_focus_date(args.period, ref_tz)
    dates = _horizon_dates(args.period, focus_d)

    try:
        eastern = collect_eastern_series(dates, ref_tz)
        western = collect_western_series(dates, ref_tz)
        market = collect_market_data(lookback_days=420)
    except (DataAcquisitionError, RuntimeError) as exc:
        print(json.dumps({"status": "error", "stage": "data_acquisition", "error": str(exc)}, ensure_ascii=False))
        return 2

    ymd = focus_d.strftime("%Y%m%d")
    store.save_raw_data(f"eastern_{args.period}_{ymd}", eastern)
    store.save_raw_data(f"western_{args.period}_{ymd}", western)
    # Persist slim market snapshot (omit huge history map from raw dump to keep repo lean)
    market_slim = {
        "fetched_utc": market["fetched_utc"],
        "assets": {
            sym: {k: v for k, v in m.items() if k != "history"}
            for sym, m in market["assets"].items()
        },
    }
    store.save_raw_data(f"market_{args.period}_{ymd}", market_slim)

    weights_doc = store.load_weights()
    rules_doc = store.load_rules()
    snapshot = build_forecast_snapshot(
        period_type=args.period,
        focus_date=focus_d,
        eastern_series=eastern,
        western_series=western,
        market_data=market,
        weights_doc=weights_doc,
        rules_doc=rules_doc,
    )

    pred_path = store.save_prediction(args.period, focus_d.isoformat(), snapshot)
    dash_path = store.outputs_dir / f"dashboard_{args.period}_{ymd}.html"
    render_forecast_dashboard(snapshot, dash_path)
    index_path = render_portal_index(store.outputs_dir)

    notify_res: Dict[str, Any] = {"sent": False, "status": "not_requested"}
    if args.notify:
        base_url = os.environ.get("PAGES_BASE_URL", "").strip().rstrip("/")
        dash_url = f"{base_url}/{dash_path.name}" if base_url else ""
        subject = f"[周期共振·{args.period.upper()}] {focus_d.isoformat()} 五大资产信号面板"
        email_html = build_forecast_email_html(snapshot, dashboard_url=dash_url)
        notify_res = send_email_notification(subject, email_html, attachment_path=dash_path)

    out = {
        "status": "ok",
        "command": "forecast",
        "period": args.period,
        "focus_date": focus_d.isoformat(),
        "prediction_file": str(pred_path),
        "dashboard_file": str(dash_path),
        "portal_file": str(index_path),
        "notify": notify_res,
        "summary": [
            {
                "symbol": a["symbol"],
                "name": a["name_zh"],
                "east": a["eastern_score"],
                "west": a["western_score"],
                "trend": a["trend_score"],
                "vol": a["volatility_level"],
                "status": a["confluence_status"],
            }
            for a in snapshot["assets"]
        ],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_review(args: argparse.Namespace, ref_tz: ZoneInfo) -> int:
    store = MemoryStore(BASE_DIR)
    as_of = date.fromisoformat(args.date) if args.date else datetime.now(ref_tz).date()

    if args.type == "auto":
        due: List[str] = []
        if is_last_us_trading_day_of_week(as_of):
            due.append("weekly")
        if is_last_us_trading_day_of_month(as_of):
            due.append("monthly")
        if is_last_us_trading_day_of_year(as_of):
            due.append("yearly")
        if not due:
            print(json.dumps({
                "status": "skipped_not_review_day",
                "as_of": as_of.isoformat(),
                "reason": "Not Friday/week-end, month-end, or year-end US trading close.",
            }, ensure_ascii=False))
            return 0
    else:
        due = [args.type]

    # Deduplicate already-completed reviews for this date unless --force
    ymd = as_of.strftime("%Y%m%d")
    if not args.force:
        due = [t for t in due if not (store.outputs_dir / f"review_{t}_{ymd}.html").exists()]
        if not due:
            print(json.dumps({
                "status": "skipped_already_reviewed",
                "as_of": as_of.isoformat(),
            }, ensure_ascii=False))
            return 0

    try:
        market = collect_market_data(lookback_days=450)
    except DataAcquisitionError as exc:
        print(json.dumps({"status": "error", "stage": "market_data", "error": str(exc)}, ensure_ascii=False))
        return 2

    results = []
    for rtype in due:
        report = run_periodic_review(
            review_type=rtype,
            as_of=as_of,
            store=store,
            market_data=market,
            ref_tz=ref_tz,
            update_memory=True,
        )
        rev_path = store.outputs_dir / f"review_{rtype}_{ymd}.html"
        render_review_dashboard(report, rev_path)

        notify_res: Dict[str, Any] = {"sent": False, "status": "not_requested"}
        if args.notify:
            base_url = os.environ.get("PAGES_BASE_URL", "").strip().rstrip("/")
            rev_url = f"{base_url}/{rev_path.name}" if base_url else ""
            subject = f"[周期复盘·{rtype.upper()}] {as_of.isoformat()} 胜率与权重自进化报告"
            email_html = build_review_email_html(report, dashboard_url=rev_url)
            notify_res = send_email_notification(subject, email_html, attachment_path=rev_path)

        results.append({
            "review_type": rtype,
            "review_file": str(rev_path),
            "eval_mode": report["eval_mode"],
            "overall": report["overall"],
            "notify": notify_res,
        })

    index_path = render_portal_index(store.outputs_dir)
    print(json.dumps({
        "status": "ok",
        "command": "review",
        "as_of": as_of.isoformat(),
        "portal_file": str(index_path),
        "reviews": results,
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_check_tz_gate(args: argparse.Namespace, ref_tz: ZoneInfo) -> int:
    """Emit SHOULD_RUN=true/false for DST-safe GitHub Actions scheduling."""
    now_local = datetime.now(ref_tz)
    match = (now_local.hour == args.target_hour)
    print(json.dumps({
        "tz": str(ref_tz),
        "local_time": now_local.isoformat(),
        "local_hour": now_local.hour,
        "target_hour": args.target_hour,
        "should_run": match,
    }))
    return 0 if match else 10


def main() -> int:
    load_dotenv(BASE_DIR / ".env")
    default_tz = os.environ.get("ASTRO_TZ", "America/Vancouver")

    parser = argparse.ArgumentParser(description="Astro-Quant Financial Metaphysics System")
    parser.add_argument("--tz", default=default_tz, help="IANA timezone (default: America/Vancouver)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_f = sub.add_parser("forecast", help="Run multi-asset forecast and render dashboard")
    p_f.add_argument("--period", choices=["daily", "weekly", "monthly", "yearly"], default="daily")
    p_f.add_argument("--date", default=None, help="Target focus date YYYY-MM-DD")
    p_f.add_argument("--notify", action="store_true", help="Send email notification if SMTP configured")

    p_r = sub.add_parser("review", help="Run periodic backtest review and self-learning weight update")
    p_r.add_argument("--type", choices=["auto", "weekly", "monthly", "yearly"], default="auto")
    p_r.add_argument("--date", default=None, help="Review as-of date YYYY-MM-DD")
    p_r.add_argument("--notify", action="store_true", help="Send email notification if SMTP configured")
    p_r.add_argument("--force", action="store_true", help="Re-run even if review file already exists")

    p_g = sub.add_parser("check-tz-gate", help="Check whether local hour matches target hour (for DST-safe UTC cron)")
    p_g.add_argument("--target-hour", type=int, required=True)

    args = parser.parse_args()
    ref_tz = ZoneInfo(args.tz)

    if args.cmd == "forecast":
        return cmd_forecast(args, ref_tz)
    if args.cmd == "review":
        return cmd_review(args, ref_tz)
    if args.cmd == "check-tz-gate":
        return cmd_check_tz_gate(args, ref_tz)
    return 1


if __name__ == "__main__":
    sys.exit(main())
