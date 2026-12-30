"""Email Notifier (Gmail / SMTP): sends compact dark-theme signal card + dashboard link & HTML attachment."""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, Optional


def _badge_style(status: str) -> str:
    if status == "多头共振":
        return "background:#064e3b;color:#34d399;border:1px solid #10b981;"
    if status == "空头共振":
        return "background:#4c0519;color:#fb7185;border:1px solid #f43f5e;"
    if status == "高波分歧":
        return "background:#451a03;color:#fbbf24;border:1px solid #f59e0b;"
    return "background:#1e293b;color:#94a3b8;border:1px solid #475569;"


def _score_color(v: float) -> str:
    if v >= 0.35:
        return "#34d399"
    if v <= -0.35:
        return "#fb7185"
    return "#cbd5e1"


def build_forecast_email_html(snapshot: Dict[str, Any], dashboard_url: str = "") -> str:
    mc = snapshot["macro_context"]
    rows = []
    for a in snapshot["assets"]:
        tp = " / ".join(t["date"][5:] for t in a["turning_days"][:2]) or "—"
        rows.append(
            f"<tr>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;font-weight:700;color:#f8fafc;'>{a['name_zh']} <span style='color:#64748b;font-size:11px;'>{a['short_code']}</span></td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;text-align:center;font-family:monospace;color:{_score_color(a['eastern_score'])};'>{a['eastern_score']:+.2f}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;text-align:center;font-family:monospace;color:{_score_color(a['western_score'])};'>{a['western_score']:+.2f}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;text-align:center;font-family:monospace;font-weight:700;color:{_score_color(a['trend_score'])};'>{a['trend_score']:+.2f}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;text-align:center;font-family:monospace;color:{'#fbbf24' if a['volatility_level']>=4 else '#cbd5e1'};'>L{a['volatility_level']}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;text-align:center;'><span style='display:inline-block;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;{_badge_style(a['confluence_status'])}'>{a['confluence_status']}</span></td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;text-align:center;font-family:monospace;color:#fbbf24;font-size:11px;'>{tp}</td>"
            f"</tr>"
        )

    upcoming_markers = []
    for t in snapshot["timeline"][:7]:
        if t.get("markers"):
            tags = " ".join(m["label"] for m in t["markers"])
            upcoming_markers.append(
                f"<span style='display:inline-block;margin:3px 4px 3px 0;padding:3px 8px;background:#141d2e;border:1px solid #26344d;border-radius:6px;font-size:11px;color:#fcd34d;'>{t['date'][5:]} {tags}</span>"
            )
    markers_block = "".join(upcoming_markers) or "<span style='color:#64748b;font-size:11px;'>近7日无强变盘星象</span>"

    cta = (
        f"<div style='margin-top:14px;'><a href='{dashboard_url}' style='display:inline-block;padding:9px 18px;background:#0284c7;color:#ffffff;text-decoration:none;border-radius:7px;font-weight:700;font-size:13px;'>打开交互式可视化仪表盘 ↗</a></div>"
        if dashboard_url
        else "<div style='margin-top:12px;font-size:11px;color:#7f91ad;'>交互式仪表盘 HTML 已随附件发送</div>"
    )

    return f"""<!DOCTYPE html>
<html><body style="margin:0;padding:16px;background:#070b12;color:#e6edf7;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;">
  <div style="max-width:720px;margin:0 auto;background:#0f1623;border:1px solid #1f2b42;border-radius:10px;padding:16px;">
    <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #1f2b42;padding-bottom:10px;margin-bottom:12px;">
      <div style="font-size:16px;font-weight:700;color:#f8fafc;">✦ 东西方周期共振信号 · {snapshot['focus_date']}</div>
      <div style="font-size:11px;color:#7dd3fc;font-family:monospace;">{mc['ganzhi']} | {mc['qimen']} | {mc['moon_sign']}</div>
    </div>
    <table style="width:100%;border-collapse:collapse;font-size:12px;">
      <thead>
        <tr style="color:#7f91ad;font-size:11px;">
          <th style="text-align:left;padding:6px 10px;border-bottom:1px solid #1f2b42;">标的</th>
          <th style="padding:6px 10px;border-bottom:1px solid #1f2b42;">东方</th>
          <th style="padding:6px 10px;border-bottom:1px solid #1f2b42;">西方</th>
          <th style="padding:6px 10px;border-bottom:1px solid #1f2b42;">综合</th>
          <th style="padding:6px 10px;border-bottom:1px solid #1f2b42;">波动</th>
          <th style="padding:6px 10px;border-bottom:1px solid #1f2b42;">状态</th>
          <th style="padding:6px 10px;border-bottom:1px solid #1f2b42;">变盘窗</th>
        </tr>
      </thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
    <div style="margin-top:12px;">{markers_block}</div>
    {cta}
  </div>
</body></html>"""


def build_review_email_html(report: Dict[str, Any], dashboard_url: str = "") -> str:
    ov = report["overall"]
    rows = []
    for a in report["assets"]:
        tp = f"{a['tp_hit_rate']:.0f}%" if a["tp_hit_rate"] is not None else "—"
        dr = f"{a['dir_accuracy']:.0f}%" if a["dir_accuracy"] is not None else "—"
        top_delta = max(a["weights_delta"].items(), key=lambda kv: abs(kv[1]))
        f_lbl = report["factor_labels"].get(top_delta[0], top_delta[0])
        rows.append(
            f"<tr>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;font-weight:700;color:#f8fafc;'>{a['name_zh']}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;text-align:center;font-family:monospace;color:#fbbf24;'>{tp}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;text-align:center;font-family:monospace;color:#34d399;'>{dr}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;text-align:center;font-family:monospace;color:#7dd3fc;'>{a['vol_corr']:+.2f}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #1f2b42;text-align:center;font-size:11px;color:#cbd5e1;'>{f_lbl} ({top_delta[1]:+.3f})</td>"
            f"</tr>"
        )
    cta = (
        f"<div style='margin-top:14px;'><a href='{dashboard_url}' style='display:inline-block;padding:9px 18px;background:#7c3aed;color:#ffffff;text-decoration:none;border-radius:7px;font-weight:700;font-size:13px;'>查看复盘进化仪表盘 ↗</a></div>"
        if dashboard_url
        else "<div style='margin-top:12px;font-size:11px;color:#7f91ad;'>复盘交互页面 HTML 已随附件发送</div>"
    )
    return f"""<!DOCTYPE html>
<html><body style="margin:0;padding:16px;background:#070b12;color:#e6edf7;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;">
  <div style="max-width:720px;margin:0 auto;background:#0f1623;border:1px solid #1f2b42;border-radius:10px;padding:16px;">
    <div style="border-bottom:1px solid #1f2b42;padding-bottom:10px;margin-bottom:12px;">
      <div style="font-size:16px;font-weight:700;color:#f8fafc;">⟳ 周期复盘自学习 · {report['review_type'].upper()} ({report['window_start']} → {report['window_end']})</div>
      <div style="margin-top:6px;font-size:12px;font-family:monospace;color:#7dd3fc;">变盘命中 {ov['tp_hit_rate']:.1f}% | 方向准确 {ov['dir_accuracy']:.1f}% | 波动相关 r={ov['vol_corr']:+.2f} | 自学习 #{ov['review_count']}</div>
    </div>
    <table style="width:100%;border-collapse:collapse;font-size:12px;">
      <thead>
        <tr style="color:#7f91ad;font-size:11px;">
          <th style="text-align:left;padding:6px 10px;border-bottom:1px solid #1f2b42;">标的</th>
          <th style="padding:6px 10px;border-bottom:1px solid #1f2b42;">变盘命中</th>
          <th style="padding:6px 10px;border-bottom:1px solid #1f2b42;">方向胜率</th>
          <th style="padding:6px 10px;border-bottom:1px solid #1f2b42;">波动相关</th>
          <th style="padding:6px 10px;border-bottom:1px solid #1f2b42;">最大权重变化 Δ</th>
        </tr>
      </thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
    {cta}
  </div>
</body></html>"""


def send_email_notification(
    subject: str,
    html_body: str,
    attachment_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Send email via Gmail/SMTP using environment variables. Skips cleanly if unconfigured."""
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "465").strip() or "465")
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    email_to = os.environ.get("EMAIL_TO", "").strip() or smtp_user

    if not smtp_user or not smtp_pass or not email_to:
        return {
            "sent": False,
            "status": "skipped_unconfigured",
            "detail": "Set SMTP_USER, SMTP_PASS, and EMAIL_TO in .env or GitHub Secrets to enable email push.",
        }

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = email_to
    msg.set_content("请使用支持 HTML 的邮件客户端查看周期共振信号卡片或打开附件仪表盘。")
    msg.add_alternative(html_body, subtype="html")

    if attachment_path and attachment_path.exists():
        msg.add_attachment(
            attachment_path.read_bytes(),
            maintype="text",
            subtype="html",
            filename=attachment_path.name,
        )

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=30) as server:
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)

    return {"sent": True, "status": "ok", "to": email_to, "subject": subject}
