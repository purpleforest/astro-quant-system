"""Single-File Dark-Theme Interactive HTML Dashboard Renderer (ECharts 5).

Strict Visual Constraints:
- Zero prose paragraphs; compact institutional dark terminal layout.
- Every badge / tag <= 12 characters.
- Forecast Dashboard: 4 modules (Resonance Heatmap, Turning Point Timeline,
  Price & Cycle Overlay, Factor Attribution Bar/Radar).
- Review Dashboard: 3 modules (Win-Rate Gauges, Forecast vs Actual Backtest Curve,
  Factor Weight Evolution Δ Chart).
- Portal Index (outputs/index.html) for instant GitHub Pages browsing.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


PERIOD_ZH = {
    "daily": "日度预测",
    "weekly": "周度预测",
    "monthly": "月度预测",
    "yearly": "年度预测",
}

REVIEW_ZH = {
    "weekly": "周度复盘",
    "monthly": "月度复盘",
    "yearly": "年度复盘",
}


COMMON_CSS = """
:root {
  --bg: #070b12;
  --panel: #0f1623;
  --panel-alt: #141d2e;
  --border: #1f2b42;
  --text: #e6edf7;
  --muted: #7f91ad;
  --bull: #10b981;
  --bull-bg: rgba(16, 185, 129, 0.14);
  --bear: #f43f5e;
  --bear-bg: rgba(244, 63, 94, 0.14);
  --warn: #f59e0b;
  --warn-bg: rgba(245, 158, 11, 0.15);
  --accent: #38bdf8;
  --purple: #a78bfa;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Inter", system-ui, sans-serif;
  font-size: 13px;
  line-height: 1.35;
  padding: 14px 16px 24px;
}
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-variant-numeric: tabular-nums; }
.topbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  background: linear-gradient(90deg, #0d1524 0%, #131e33 100%);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 14px;
  margin-bottom: 12px;
}
.brand { display: flex; align-items: center; gap: 10px; }
.brand-title { font-size: 16px; font-weight: 700; letter-spacing: 0.4px; color: #f8fafc; }
.pill-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.pill {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 3px 8px; border-radius: 6px; font-size: 11px; font-weight: 600;
  background: var(--panel-alt); border: 1px solid var(--border); color: #cbd5e1;
  white-space: nowrap;
}
.pill.cyan { border-color: rgba(56,189,248,.4); color: #7dd3fc; background: rgba(56,189,248,.10); }
.pill.amber { border-color: rgba(245,158,11,.45); color: #fcd34d; background: rgba(245,158,11,.10); }
.pill.purple { border-color: rgba(167,139,250,.45); color: #ddd6fe; background: rgba(167,139,250,.12); }
.pill.rose { border-color: rgba(244,63,94,.45); color: #fda4af; background: rgba(244,63,94,.12); }
.grid-2 { display: grid; grid-template-columns: 1.45fr 1fr; gap: 12px; margin-top: 12px; }
@media (max-width: 1080px) { .grid-2 { grid-template-columns: 1fr; } }
.card {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px 14px;
}
.card-head {
  display: flex; align-items: center; justify-content: space-between;
  gap: 8px; margin-bottom: 10px; flex-wrap: wrap;
}
.card-title { font-size: 13px; font-weight: 700; color: #f1f5f9; display: flex; align-items: center; gap: 6px; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--accent); display: inline-block; }
.tabs { display: flex; gap: 4px; flex-wrap: wrap; }
.tab-btn {
  background: var(--panel-alt); color: var(--muted); border: 1px solid var(--border);
  border-radius: 6px; padding: 4px 10px; font-size: 12px; font-weight: 600;
  cursor: pointer; transition: all .15s ease;
}
.tab-btn:hover { color: var(--text); border-color: #33486b; }
.tab-btn.active { background: rgba(56,189,248,.16); color: #7dd3fc; border-color: var(--accent); }
table.matrix { width: 100%; border-collapse: collapse; }
table.matrix th {
  text-align: center; font-size: 11px; font-weight: 600; color: var(--muted);
  padding: 7px 8px; border-bottom: 1px solid var(--border); white-space: nowrap;
}
table.matrix th:first-child { text-align: left; }
table.matrix td {
  text-align: center; padding: 8px; border-bottom: 1px solid rgba(31,43,66,.55);
  white-space: nowrap;
}
table.matrix tbody tr { cursor: pointer; transition: background .12s; }
table.matrix tbody tr:hover { background: rgba(56,189,248,.06); }
table.matrix tbody tr.selected { background: rgba(56,189,248,.12); }
.asset-cell { display: flex; align-items: center; gap: 8px; text-align: left; }
.code-tag {
  font-size: 11px; font-weight: 700; padding: 2px 6px; border-radius: 4px;
  background: #1a263d; color: #93c5fd; border: 1px solid #293b5c;
}
.asset-name { font-weight: 700; color: #f8fafc; }
.wx-tag { font-size: 10px; color: var(--muted); }
.heat-val {
  display: inline-block; min-width: 56px; padding: 3px 8px; border-radius: 6px;
  font-weight: 700; font-size: 12px;
}
.vol-bars { display: inline-flex; gap: 3px; align-items: center; }
.vbar { width: 7px; height: 13px; border-radius: 2px; background: #1e293b; }
.vbar.on-1 { background: #38bdf8; }
.vbar.on-2 { background: #22c55e; }
.vbar.on-3 { background: #eab308; }
.vbar.on-4 { background: #f97316; }
.vbar.on-5 { background: #f43f5e; }
.badge {
  display: inline-block; padding: 3px 9px; border-radius: 999px;
  font-size: 11px; font-weight: 700; letter-spacing: 0.3px;
}
.badge-bull { background: var(--bull-bg); color: #34d399; border: 1px solid rgba(16,185,129,.45); }
.badge-bear { background: var(--bear-bg); color: #fb7185; border: 1px solid rgba(244,63,94,.45); }
.badge-warn { background: var(--warn-bg); color: #fbbf24; border: 1px solid rgba(245,158,11,.5); }
.badge-flat { background: rgba(148,163,184,.12); color: #94a3b8; border: 1px solid rgba(148,163,184,.3); }
.chart-box { width: 100%; }
.pct-wrap { display: inline-flex; align-items: center; gap: 6px; }
.pct-track { width: 54px; height: 6px; background: #1e293b; border-radius: 3px; overflow: hidden; }
.pct-fill { height: 100%; border-radius: 3px; }
.gauge-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
@media (max-width: 780px) { .gauge-grid { grid-template-columns: 1fr; } }
.kpi-strip { display: grid; grid-template-columns: repeat(5, 1fr); gap: 8px; margin-top: 10px; }
@media (max-width: 900px) { .kpi-strip { grid-template-columns: repeat(2, 1fr); } }
.kpi-tile {
  background: var(--panel-alt); border: 1px solid var(--border); border-radius: 8px;
  padding: 8px 10px; cursor: pointer; transition: border-color .15s;
}
.kpi-tile.selected, .kpi-tile:hover { border-color: var(--accent); }
.kpi-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 5px; }
.kpi-metrics { display: flex; justify-content: space-between; font-size: 11px; color: var(--muted); }
.kpi-metrics strong { color: var(--text); font-size: 12px; }
"""


def render_forecast_dashboard(snapshot: Dict[str, Any], out_path: Path) -> Path:
    """Render the 4-module interactive Forecast HTML Dashboard."""
    period_zh = PERIOD_ZH.get(snapshot["period_type"], snapshot["period_type"])
    mc = snapshot["macro_context"]
    data_json = json.dumps(snapshot, ensure_ascii=False)

    retro_pill = (
        f"<span class='pill rose'>↺逆行 {'/'.join(mc['retrograde'][:4])}</span>"
        if mc.get("retrograde")
        else "<span class='pill'>↺无逆行</span>"
    )
    voc_pill = (
        f"<span class='pill amber'>⚠️盘中VOC {mc['voc_session_hours']:.1f}h</span>"
        if mc.get("voc_session_hours", 0) >= 1.0
        else "<span class='pill'>✓无盘中VOC</span>"
    )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{period_zh} · {snapshot['focus_date']} | 东西方周期共振面板</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"></script>
<style>{COMMON_CSS}</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">
      <span class="brand-title">✦ 东西方周期共振仪表盘</span>
      <span class="pill cyan">{period_zh}</span>
      <span class="pill mono">{snapshot['focus_date']}</span>
      <span class="pill purple">自学习 #{snapshot.get('weights_review_count', 0)}</span>
    </div>
    <div class="pill-row">
      <span class="pill amber">{mc['yun']}</span>
      <span class="pill">{mc['ganzhi']}</span>
      <span class="pill">⚡{mc['solar_term']}</span>
      <span class="pill">{mc['hexagram']}</span>
      <span class="pill">{mc['jianchu']}</span>
      <span class="pill">{mc['qimen']}</span>
      <span class="pill">{mc['moon_sign']}</span>
      {retro_pill}
      {voc_pill}
    </div>
  </div>

  <!-- Module 1: Resonance Heatmap -->
  <div class="card">
    <div class="card-head">
      <div class="card-title"><span class="dot"></span>顶栏共振热力矩阵</div>
      <div class="pill-row">
        <span class="pill">窗口 {snapshot['horizon_start']} → {snapshot['horizon_end']}</span>
        <span class="pill">点击标的联动下表</span>
      </div>
    </div>
    <div style="overflow-x:auto;">
      <table class="matrix" id="heatmap-table">
        <thead>
          <tr>
            <th>标的 / 五行</th>
            <th>最新价 / 日涨跌</th>
            <th>52周分位</th>
            <th>东方得分</th>
            <th>西方得分</th>
            <th>综合趋势分 (-5~+5)</th>
            <th>波动率等级 (1~5)</th>
            <th>共振状态</th>
            <th>近期变盘窗</th>
          </tr>
        </thead>
        <tbody id="heatmap-body"></tbody>
      </table>
    </div>
  </div>

  <!-- Module 2: Turning Point Timeline -->
  <div class="card" style="margin-top:12px;">
    <div class="card-head">
      <div class="card-title"><span class="dot" style="background:#f59e0b;"></span>变盘时间轴甘特图</div>
      <div class="pill-row">
        <span class="pill">⚡节气</span>
        <span class="pill">↺逆行停滞</span>
        <span class="pill">🌑日月食/朔望</span>
        <span class="pill">⚠️月空亡VOC</span>
        <span class="pill">💥破日</span>
      </div>
    </div>
    <div id="timeline-chart" class="chart-box" style="height:265px;"></div>
  </div>

  <!-- Module 3 & 4 -->
  <div class="grid-2">
    <div class="card">
      <div class="card-head">
        <div class="card-title"><span class="dot" style="background:#10b981;"></span>价格与周期叠加图</div>
        <div class="tabs" id="asset-tabs"></div>
      </div>
      <div id="overlay-chart" class="chart-box" style="height:355px;"></div>
    </div>

    <div class="card">
      <div class="card-head">
        <div class="card-title"><span class="dot" style="background:#a78bfa;"></span>因子贡献与自学习权重</div>
        <div class="tabs">
          <button class="tab-btn active" id="btn-bar" onclick="setAttrMode('bar')">条形图</button>
          <button class="tab-btn" id="btn-radar" onclick="setAttrMode('radar')">雷达图</button>
        </div>
      </div>
      <div id="factor-chart" class="chart-box" style="height:355px;"></div>
    </div>
  </div>

<script>
const DATA = {data_json};
let selectedIdx = 0;
let attrMode = 'bar';

const timelineChart = echarts.init(document.getElementById('timeline-chart'));
const overlayChart = echarts.init(document.getElementById('overlay-chart'));
const factorChart = echarts.init(document.getElementById('factor-chart'));

function scoreStyle(v) {{
  const a = Math.min(0.45, Math.abs(v) / 5.0 * 0.42 + 0.06);
  if (v >= 0.35) return `background:rgba(16,185,129,${{a.toFixed(2)}});color:#6ee7b7;border:1px solid rgba(16,185,129,0.45);`;
  if (v <= -0.35) return `background:rgba(244,63,94,${{a.toFixed(2)}});color:#fda4af;border:1px solid rgba(244,63,94,0.45);`;
  return `background:rgba(148,163,184,0.10);color:#cbd5e1;border:1px solid rgba(148,163,184,0.25);`;
}}

function badgeClass(status) {{
  if (status === '多头共振') return 'badge badge-bull';
  if (status === '空头共振') return 'badge badge-bear';
  if (status === '高波分歧') return 'badge badge-warn';
  return 'badge badge-flat';
}}

function volBars(lvl) {{
  let html = '<span class="vol-bars">';
  for (let i = 1; i <= 5; i++) {{
    html += `<span class="vbar ${{i <= lvl ? 'on-' + lvl : ''}}"></span>`;
  }}
  html += `<span class="mono" style="margin-left:5px;font-weight:700;color:${{lvl>=4?'#fbbf24':'#cbd5e1'}}">L${{lvl}}</span></span>`;
  return html;
}}

function fmtPrice(p) {{
  if (p >= 1000) return p.toLocaleString('en-US', {{minimumFractionDigits: 1, maximumFractionDigits: 1}});
  return p.toLocaleString('en-US', {{minimumFractionDigits: 2, maximumFractionDigits: 2}});
}}

function renderHeatmap() {{
  const tbody = document.getElementById('heatmap-body');
  tbody.innerHTML = DATA.assets.map((a, idx) => {{
    const pct = Math.round(a.percentile_52w * 100);
    const pctColor = pct >= 80 ? '#f43f5e' : (pct <= 20 ? '#10b981' : '#38bdf8');
    const retColor = a.ret_1d_pct >= 0 ? '#34d399' : '#fb7185';
    const sign = a.ret_1d_pct >= 0 ? '+' : '';
    const tpStr = a.turning_days.length
      ? a.turning_days.slice(0, 2).map(t => t.date.slice(5)).join(' / ')
      : '—';
    return `<tr class="${{idx === selectedIdx ? 'selected' : ''}}" onclick="selectAsset(${{idx}})">
      <td>
        <div class="asset-cell">
          <span class="code-tag mono">${{a.short_code}}</span>
          <div>
            <div class="asset-name">${{a.name_zh}}</div>
            <div class="wx-tag">${{a.wuxing}} · ATR ${{a.atr_pct}}%</div>
          </div>
        </div>
      </td>
      <td class="mono">
        <div style="font-weight:700;">${{fmtPrice(a.close)}}</div>
        <div style="font-size:11px;color:${{retColor}}">${{sign}}${{a.ret_1d_pct.toFixed(2)}}%</div>
      </td>
      <td>
        <div class="pct-wrap">
          <div class="pct-track"><div class="pct-fill" style="width:${{pct}}%;background:${{pctColor}};"></div></div>
          <span class="mono" style="font-size:11px;color:${{pctColor}}">${{pct}}%</span>
        </div>
      </td>
      <td><span class="heat-val mono" style="${{scoreStyle(a.eastern_score)}}">${{a.eastern_score >= 0 ? '+' : ''}}${{a.eastern_score.toFixed(2)}}</span></td>
      <td><span class="heat-val mono" style="${{scoreStyle(a.western_score)}}">${{a.western_score >= 0 ? '+' : ''}}${{a.western_score.toFixed(2)}}</span></td>
      <td><span class="heat-val mono" style="${{scoreStyle(a.trend_score)}}">${{a.trend_score >= 0 ? '+' : ''}}${{a.trend_score.toFixed(2)}}</span></td>
      <td>${{volBars(a.volatility_level)}}</td>
      <td><span class="${{badgeClass(a.confluence_status)}}">${{a.confluence_status}}</span></td>
      <td class="mono" style="font-size:11px;color:#fbbf24;">${{tpStr}}</td>
    </tr>`;
  }}).join('');
}}

function renderTabs() {{
  const el = document.getElementById('asset-tabs');
  el.innerHTML = DATA.assets.map((a, i) =>
    `<button class="tab-btn ${{i === selectedIdx ? 'active' : ''}}" onclick="selectAsset(${{i}})">${{a.name_zh}}</button>`
  ).join('');
}}

function renderTimeline() {{
  const dates = DATA.timeline.map(t => t.date.slice(5));
  const yLabels = DATA.assets.map(a => a.name_zh).concat(['触发节点']);
  const heatData = [];
  DATA.timeline.forEach((t, xIdx) => {{
    DATA.assets.forEach((a, yIdx) => {{
      const v = t.per_asset_vol[a.short_code] || 1;
      heatData.push([xIdx, yIdx, v]);
    }});
  }});

  const markerPoints = [];
  DATA.timeline.forEach((t, xIdx) => {{
    if (t.markers && t.markers.length) {{
      const icons = t.markers.map(m => m.icon).join('');
      const labels = t.markers.map(m => m.label).join(' ');
      markerPoints.push({{
        value: [xIdx, DATA.assets.length, t.max_vol],
        iconText: icons,
        labels: labels,
        itemStyle: {{ color: t.max_vol >= 4 ? '#f59e0b' : '#38bdf8' }}
      }});
    }}
  }});

  timelineChart.setOption({{
    backgroundColor: 'transparent',
    tooltip: {{
      backgroundColor: '#0b1220',
      borderColor: '#334155',
      textStyle: {{ color: '#e2e8f0', fontSize: 12 }},
      formatter: function(p) {{
        const t = DATA.timeline[p.value[0]];
        if (!t) return '';
        const tags = (t.markers || []).map(m => m.label).join(' · ') || '无强触发';
        return `<div class="mono"><b>${{t.date}}</b> · ${{t.day_gz}}日(${{t.jianchu}})</div>`
          + `<div>奇门: ${{t.qimen}}·${{t.zhishi}} | 月入${{t.moon_sign}}</div>`
          + `<div>波动均值: <b>L${{t.avg_vol}}</b> | 趋势均值: <b>${{t.avg_trend >= 0 ? '+' : ''}}${{t.avg_trend}}</b></div>`
          + `<div style="color:#fbbf24;margin-top:3px;">${{tags}}</div>`;
      }}
    }},
    grid: {{ top: 14, left: 74, right: 20, bottom: 32 }},
    xAxis: {{
      type: 'category',
      data: dates,
      axisLine: {{ lineStyle: {{ color: '#26344d' }} }},
      axisLabel: {{ color: '#94a3b8', fontSize: 11 }},
      splitArea: {{ show: false }}
    }},
    yAxis: {{
      type: 'category',
      data: yLabels,
      axisLine: {{ lineStyle: {{ color: '#26344d' }} }},
      axisLabel: {{ color: '#cbd5e1', fontSize: 11, fontWeight: 600 }}
    }},
    visualMap: {{
      min: 1, max: 5, show: false, seriesIndex: 0,
      inRange: {{
        color: ['#132238', '#164e63', '#854d0e', '#c2410c', '#be123c']
      }}
    }},
    series: [
      {{
        name: '波动热力',
        type: 'heatmap',
        data: heatData,
        label: {{
          show: dates.length <= 20,
          color: '#e2e8f0',
          fontSize: 11,
          formatter: p => 'L' + p.value[2]
        }},
        itemStyle: {{ borderColor: '#0f1623', borderWidth: 2, borderRadius: 4 }}
      }},
      {{
        name: '变盘节点',
        type: 'scatter',
        symbolSize: 22,
        data: markerPoints,
        label: {{
          show: true,
          formatter: p => p.data.iconText,
          color: '#0f172a',
          fontSize: 12,
          fontWeight: 700
        }}
      }}
    ]
  }});
}}

function renderOverlay() {{
  const asset = DATA.assets[selectedIdx];
  const hist = asset.klines.slice(-45);
  const histDates = hist.map(k => k.date);
  const lastHistDate = histDates[histDates.length - 1];
  const lastClose = hist[hist.length - 1].close;

  const futSeries = asset.daily_series.filter(d => d.date > lastHistDate);
  const allDates = histDates.concat(futSeries.map(d => d.date));

  // ECharts candlestick format: [open, close, low, high]
  const kData = hist.map(k => [k.open, k.close, k.low, k.high]).concat(futSeries.map(() => null));

  // Projected directional trajectory guide on future axis
  const projData = histDates.map((_, i) => i === histDates.length - 1 ? lastClose : null);
  let curP = lastClose;
  const stepUnit = lastClose * Math.max(0.004, asset.atr_pct / 100.0 * 0.28);
  const markAreas = [];
  const arrowPoints = [];

  futSeries.forEach((d, idx) => {{
    curP = curP + (d.trend_score / 5.0) * stepUnit;
    projData.push(Number(curP.toFixed(4)));
    if (d.volatility_level >= 4) {{
      const color = d.trend_score >= 0.4
        ? 'rgba(16,185,129,0.16)'
        : (d.trend_score <= -0.4 ? 'rgba(244,63,94,0.16)' : 'rgba(245,158,11,0.18)');
      markAreas.push([
        {{ xAxis: d.date, itemStyle: {{ color }} }},
        {{ xAxis: d.date }}
      ]);
      arrowPoints.push({{
        coord: [d.date, Number(curP.toFixed(4))],
        value: d.trend_score >= 0 ? '▲' : '▼',
        itemStyle: {{ color: d.trend_score >= 0 ? '#10b981' : '#f43f5e' }}
      }});
    }}
  }});

  // Trend score bar on secondary axis across future dates
  const trendBars = histDates.map(() => null).concat(futSeries.map(d => d.trend_score));

  overlayChart.setOption({{
    backgroundColor: 'transparent',
    tooltip: {{
      trigger: 'axis',
      axisPointer: {{ type: 'cross' }},
      backgroundColor: '#0b1220',
      borderColor: '#334155',
      textStyle: {{ color: '#e2e8f0', fontSize: 12 }}
    }},
    legend: {{
      top: 0, right: 8, textStyle: {{ color: '#94a3b8', fontSize: 11 }},
      data: ['实盘K线', '周期指引', '趋势得分']
    }},
    grid: [
      {{ left: 58, right: 44, top: 28, height: '62%' }},
      {{ left: 58, right: 44, top: '76%', height: '16%' }}
    ],
    xAxis: [
      {{
        type: 'category', data: allDates, gridIndex: 0,
        axisLine: {{ lineStyle: {{ color: '#26344d' }} }},
        axisLabel: {{ color: '#94a3b8', fontSize: 10, formatter: v => v.slice(5) }}
      }},
      {{
        type: 'category', data: allDates, gridIndex: 1,
        axisLine: {{ lineStyle: {{ color: '#26344d' }} }},
        axisLabel: {{ show: false }}
      }}
    ],
    yAxis: [
      {{
        scale: true, gridIndex: 0,
        splitLine: {{ lineStyle: {{ color: 'rgba(38,52,77,0.45)' }} }},
        axisLabel: {{ color: '#94a3b8', fontSize: 10 }}
      }},
      {{
        min: -5, max: 5, gridIndex: 1, splitNumber: 2,
        splitLine: {{ lineStyle: {{ color: 'rgba(38,52,77,0.35)' }} }},
        axisLabel: {{ color: '#94a3b8', fontSize: 10 }}
      }}
    ],
    series: [
      {{
        name: '实盘K线',
        type: 'candlestick',
        xAxisIndex: 0, yAxisIndex: 0,
        data: kData,
        itemStyle: {{
          color: '#10b981', color0: '#f43f5e',
          borderColor: '#10b981', borderColor0: '#f43f5e'
        }},
        markArea: {{ silent: true, data: markAreas }}
      }},
      {{
        name: '周期指引',
        type: 'line',
        xAxisIndex: 0, yAxisIndex: 0,
        data: projData,
        smooth: 0.3,
        lineStyle: {{ color: '#38bdf8', width: 2, type: 'dashed' }},
        symbol: 'circle', symbolSize: 5,
        itemStyle: {{ color: '#38bdf8' }},
        markPoint: {{
          symbol: 'pin', symbolSize: 28,
          label: {{ color: '#fff', fontSize: 11, fontWeight: 700 }},
          data: arrowPoints
        }}
      }},
      {{
        name: '趋势得分',
        type: 'bar',
        xAxisIndex: 1, yAxisIndex: 1,
        data: trendBars.map(v => v === null ? null : {{
          value: v,
          itemStyle: {{ color: v >= 0 ? '#10b981' : '#f43f5e', borderRadius: 2 }}
        }})
      }}
    ]
  }}, true);
}}

function renderFactorAttr() {{
  const asset = DATA.assets[selectedIdx];
  const keys = Object.keys(DATA.factor_labels);
  const labels = keys.map(k => DATA.factor_labels[k] + ' w' + (asset.factor_weights[k] || 1).toFixed(2));
  const vals = keys.map(k => Number((asset.factor_contributions[k] || 0).toFixed(3)));

  if (attrMode === 'bar') {{
    factorChart.setOption({{
      backgroundColor: 'transparent',
      tooltip: {{
        trigger: 'axis', axisPointer: {{ type: 'shadow' }},
        backgroundColor: '#0b1220', borderColor: '#334155',
        textStyle: {{ color: '#e2e8f0', fontSize: 12 }}
      }},
      grid: {{ left: 138, right: 26, top: 10, bottom: 24 }},
      xAxis: {{
        type: 'value',
        splitLine: {{ lineStyle: {{ color: 'rgba(38,52,77,0.45)' }} }},
        axisLabel: {{ color: '#94a3b8', fontSize: 10 }}
      }},
      yAxis: {{
        type: 'category',
        data: labels,
        inverse: true,
        axisLine: {{ lineStyle: {{ color: '#26344d' }} }},
        axisLabel: {{ color: '#cbd5e1', fontSize: 11 }}
      }},
      series: [{{
        name: '加权贡献',
        type: 'bar',
        barWidth: 14,
        data: vals.map(v => ({{
          value: v,
          itemStyle: {{
            color: v >= 0 ? '#10b981' : '#f43f5e',
            borderRadius: v >= 0 ? [0, 4, 4, 0] : [4, 0, 0, 4]
          }}
        }})),
        label: {{
          show: true, position: 'right', color: '#e2e8f0', fontSize: 10,
          formatter: p => (p.value >= 0 ? '+' : '') + p.value.toFixed(2)
        }}
      }}]
    }}, true);
  }} else {{
    const absVals = vals.map(v => Number(Math.abs(v).toFixed(3)));
    const wVals = keys.map(k => Number((asset.factor_weights[k] || 1).toFixed(2)));
    const maxV = Math.max(1.5, ...absVals, ...wVals);
    factorChart.setOption({{
      backgroundColor: 'transparent',
      tooltip: {{ backgroundColor: '#0b1220', borderColor: '#334155', textStyle: {{ color: '#e2e8f0', fontSize: 12 }} }},
      legend: {{ bottom: 0, textStyle: {{ color: '#94a3b8', fontSize: 11 }}, data: ['信号强度', '当前权重'] }},
      radar: {{
        radius: '66%',
        indicator: keys.map(k => ({{ name: DATA.factor_labels[k].slice(3), max: maxV }})),
        axisName: {{ color: '#cbd5e1', fontSize: 11 }},
        splitArea: {{ areaStyle: {{ color: ['rgba(15,22,35,0.6)', 'rgba(20,29,46,0.6)'] }} }},
        splitLine: {{ lineStyle: {{ color: '#26344d' }} }},
        axisLine: {{ lineStyle: {{ color: '#26344d' }} }}
      }},
      series: [{{
        type: 'radar',
        data: [
          {{
            value: absVals, name: '信号强度',
            lineStyle: {{ color: '#38bdf8', width: 2 }},
            areaStyle: {{ color: 'rgba(56,189,248,0.22)' }},
            itemStyle: {{ color: '#38bdf8' }}
          }},
          {{
            value: wVals, name: '当前权重',
            lineStyle: {{ color: '#a78bfa', width: 2 }},
            areaStyle: {{ color: 'rgba(167,139,250,0.16)' }},
            itemStyle: {{ color: '#a78bfa' }}
          }}
        ]
      }}]
    }}, true);
  }}
}}

function selectAsset(idx) {{
  selectedIdx = idx;
  renderHeatmap();
  renderTabs();
  renderOverlay();
  renderFactorAttr();
}}

function setAttrMode(mode) {{
  attrMode = mode;
  document.getElementById('btn-bar').classList.toggle('active', mode === 'bar');
  document.getElementById('btn-radar').classList.toggle('active', mode === 'radar');
  renderFactorAttr();
}}

renderHeatmap();
renderTabs();
renderTimeline();
renderOverlay();
renderFactorAttr();
window.addEventListener('resize', () => {{
  timelineChart.resize(); overlayChart.resize(); factorChart.resize();
}});
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    return out_path


def render_review_dashboard(report: Dict[str, Any], out_path: Path) -> Path:
    """Render the 3-module interactive Periodic Review & Self-Learning HTML Dashboard."""
    rtype_zh = REVIEW_ZH.get(report["review_type"], report["review_type"])
    ov = report["overall"]
    data_json = json.dumps(report, ensure_ascii=False)

    rules_pills = "".join(
        f"<span class='pill purple'>+{r['asset']} {r['adjustment'][:12]}</span>"
        for r in report.get("new_rules", [])[:3]
    ) or "<span class='pill'>规则库稳定</span>"

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{rtype_zh} · {report['as_of']} | 周期复盘自学习</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"></script>
<style>{COMMON_CSS}</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">
      <span class="brand-title">⟳ 周期复盘与权重自进化面板</span>
      <span class="pill cyan">{rtype_zh}</span>
      <span class="pill mono">{report['window_start']} → {report['window_end']}</span>
      <span class="pill amber">{report['eval_mode_zh']}</span>
    </div>
    <div class="pill-row">
      <span class="pill purple">累计自学习 #{ov['review_count']}</span>
      {rules_pills}
    </div>
  </div>

  <!-- Module 1: Core Win-Rate Gauges -->
  <div class="card">
    <div class="card-head">
      <div class="card-title"><span class="dot"></span>核心胜率仪表盘</div>
      <div class="pill-row">
        <span class="pill mono">变盘 {ov['tp_hits']}/{ov['tp_total']}</span>
        <span class="pill mono">方向 {ov['dir_hits']}/{ov['dir_total']}</span>
        <span class="pill mono">波动相关 r={ov['vol_corr']:+.2f}</span>
      </div>
    </div>
    <div class="gauge-grid">
      <div id="gauge-tp" class="chart-box" style="height:190px;"></div>
      <div id="gauge-dir" class="chart-box" style="height:190px;"></div>
      <div id="gauge-vol" class="chart-box" style="height:190px;"></div>
    </div>
    <div class="kpi-strip" id="asset-strip"></div>
  </div>

  <!-- Module 2 & 3 -->
  <div class="grid-2">
    <div class="card">
      <div class="card-head">
        <div class="card-title"><span class="dot" style="background:#10b981;"></span>预测 vs 实盘叠加回测曲线</div>
        <div class="pill-row">
          <span class="pill" style="color:#34d399;">✓ 命中拐点</span>
          <span class="pill" style="color:#fb7185;">✗ 失效拐点</span>
        </div>
      </div>
      <div id="backtest-chart" class="chart-box" style="height:350px;"></div>
    </div>

    <div class="card">
      <div class="card-head">
        <div class="card-title"><span class="dot" style="background:#a78bfa;"></span>因子权重进化趋势 (Δ)</div>
        <div class="pill-row">
          <span class="pill">lr=0.05</span>
          <span class="pill">[0.1, 2.5] 归一化</span>
        </div>
      </div>
      <div id="weights-chart" class="chart-box" style="height:350px;"></div>
    </div>
  </div>

<script>
const REPORT = {data_json};
let selectedIdx = 0;

const gTp = echarts.init(document.getElementById('gauge-tp'));
const gDir = echarts.init(document.getElementById('gauge-dir'));
const gVol = echarts.init(document.getElementById('gauge-vol'));
const btChart = echarts.init(document.getElementById('backtest-chart'));
const wChart = echarts.init(document.getElementById('weights-chart'));

function makeGauge(chart, title, value, min, max, unit, color) {{
  chart.setOption({{
    backgroundColor: 'transparent',
    series: [{{
      type: 'gauge',
      min, max,
      startAngle: 205, endAngle: -25,
      radius: '92%',
      progress: {{ show: true, width: 12, roundCap: true, itemStyle: {{ color }} }},
      axisLine: {{ roundCap: true, lineStyle: {{ width: 12, color: [[1, '#1e293b']] }} }},
      pointer: {{ show: false }},
      axisTick: {{ show: false }},
      splitLine: {{ show: false }},
      axisLabel: {{ show: false }},
      title: {{ offsetCenter: [0, '62%'], color: '#94a3b8', fontSize: 12, fontWeight: 600 }},
      detail: {{
        valueAnimation: true,
        offsetCenter: [0, '8%'],
        fontSize: 24, fontWeight: 700, color: '#f8fafc',
        formatter: v => (min < 0 && v > 0 ? '+' : '') + Number(v).toFixed(unit === '%' ? 1 : 2) + unit
      }},
      data: [{{ value, name: title }}]
    }}]
  }});
}}

function renderGauges() {{
  const ov = REPORT.overall;
  makeGauge(gTp, '变盘窗命中率', ov.tp_hit_rate || 0, 0, 100, '%', '#f59e0b');
  makeGauge(gDir, '方向准确率', ov.dir_accuracy || 0, 0, 100, '%', '#10b981');
  makeGauge(gVol, '波动率相关性', ov.vol_corr || 0, -1, 1, '', '#38bdf8');
}}

function renderStrip() {{
  const el = document.getElementById('asset-strip');
  el.innerHTML = REPORT.assets.map((a, idx) => {{
    const tp = a.tp_hit_rate !== null ? a.tp_hit_rate.toFixed(0) + '%' : '—';
    const dr = a.dir_accuracy !== null ? a.dir_accuracy.toFixed(0) + '%' : '—';
    return `<div class="kpi-tile ${{idx === selectedIdx ? 'selected' : ''}}" onclick="selectAsset(${{idx}})">
      <div class="kpi-head">
        <span class="asset-name">${{a.name_zh}}</span>
        <span class="code-tag mono">${{a.short_code}}</span>
      </div>
      <div class="kpi-metrics mono">
        <span>变盘 <strong>${{tp}}</strong></span>
        <span>方向 <strong>${{dr}}</strong></span>
        <span>r <strong>${{a.vol_corr >= 0 ? '+' : ''}}${{a.vol_corr.toFixed(2)}}</strong></span>
      </div>
    </div>`;
  }}).join('');
}}

function renderBacktest() {{
  const a = REPORT.assets[selectedIdx];
  const dates = a.curve.map(c => c.date.slice(5));
  const closes = a.curve.map(c => c.close);
  const preds = a.curve.map(c => c.pred_trend);
  const hits = [];
  const misses = [];
  a.curve.forEach((c, idx) => {{
    if (c.tp_status === 'hit') hits.push([idx, c.close]);
    if (c.tp_status === 'miss') misses.push([idx, c.close]);
  }});

  btChart.setOption({{
    backgroundColor: 'transparent',
    tooltip: {{
      trigger: 'axis',
      backgroundColor: '#0b1220', borderColor: '#334155',
      textStyle: {{ color: '#e2e8f0', fontSize: 12 }}
    }},
    legend: {{ top: 0, right: 8, textStyle: {{ color: '#94a3b8', fontSize: 11 }}, data: ['实盘收盘', '预测趋势', '命中拐点', '失效拐点'] }},
    grid: [
      {{ left: 56, right: 20, top: 28, height: '58%' }},
      {{ left: 56, right: 20, top: '74%', height: '18%' }}
    ],
    xAxis: [
      {{ type: 'category', data: dates, gridIndex: 0, axisLine: {{ lineStyle: {{ color: '#26344d' }} }}, axisLabel: {{ color: '#94a3b8', fontSize: 10 }} }},
      {{ type: 'category', data: dates, gridIndex: 1, axisLine: {{ lineStyle: {{ color: '#26344d' }} }}, axisLabel: {{ show: false }} }}
    ],
    yAxis: [
      {{ scale: true, gridIndex: 0, splitLine: {{ lineStyle: {{ color: 'rgba(38,52,77,0.45)' }} }}, axisLabel: {{ color: '#94a3b8', fontSize: 10 }} }},
      {{ min: -5, max: 5, gridIndex: 1, splitNumber: 2, splitLine: {{ lineStyle: {{ color: 'rgba(38,52,77,0.35)' }} }}, axisLabel: {{ color: '#94a3b8', fontSize: 10 }} }}
    ],
    series: [
      {{
        name: '实盘收盘', type: 'line', xAxisIndex: 0, yAxisIndex: 0, data: closes,
        smooth: 0.15, lineStyle: {{ color: '#38bdf8', width: 2 }}, showSymbol: false
      }},
      {{
        name: '命中拐点', type: 'scatter', xAxisIndex: 0, yAxisIndex: 0, data: hits,
        symbolSize: 22, itemStyle: {{ color: '#10b981' }},
        label: {{ show: true, formatter: '✓', color: '#fff', fontSize: 13, fontWeight: 700 }}
      }},
      {{
        name: '失效拐点', type: 'scatter', xAxisIndex: 0, yAxisIndex: 0, data: misses,
        symbolSize: 22, itemStyle: {{ color: '#f43f5e' }},
        label: {{ show: true, formatter: '✗', color: '#fff', fontSize: 13, fontWeight: 700 }}
      }},
      {{
        name: '预测趋势', type: 'bar', xAxisIndex: 1, yAxisIndex: 1,
        data: preds.map(v => v === null ? null : {{
          value: v, itemStyle: {{ color: v >= 0 ? '#10b981' : '#f43f5e' }}
        }})
      }}
    ]
  }}, true);
}}

function renderWeights() {{
  const a = REPORT.assets[selectedIdx];
  const keys = Object.keys(REPORT.factor_labels);
  const labels = keys.map(k => REPORT.factor_labels[k]);
  const before = keys.map(k => a.weights_before[k]);
  const after = keys.map(k => a.weights_after[k]);
  const deltas = keys.map(k => a.weights_delta[k]);

  wChart.setOption({{
    backgroundColor: 'transparent',
    tooltip: {{
      trigger: 'axis', axisPointer: {{ type: 'shadow' }},
      backgroundColor: '#0b1220', borderColor: '#334155',
      textStyle: {{ color: '#e2e8f0', fontSize: 12 }},
      formatter: function(params) {{
        const i = params[0].dataIndex;
        const d = deltas[i];
        const dc = d >= 0 ? '#34d399' : '#fb7185';
        return `<div><b>${{labels[i]}}</b></div>`
          + `<div class="mono">复盘前: ${{before[i].toFixed(3)}} → 复盘后: <b>${{after[i].toFixed(3)}}</b></div>`
          + `<div class="mono" style="color:${{dc}}">Δ ${{d >= 0 ? '+' : ''}}${{d.toFixed(4)}}</div>`;
      }}
    }},
    legend: {{ top: 0, right: 8, textStyle: {{ color: '#94a3b8', fontSize: 11 }}, data: ['复盘前', '复盘后'] }},
    grid: {{ left: 108, right: 48, top: 26, bottom: 20 }},
    xAxis: {{
      type: 'value', min: 0, max: 2.5,
      splitLine: {{ lineStyle: {{ color: 'rgba(38,52,77,0.45)' }} }},
      axisLabel: {{ color: '#94a3b8', fontSize: 10 }}
    }},
    yAxis: {{
      type: 'category', data: labels, inverse: true,
      axisLine: {{ lineStyle: {{ color: '#26344d' }} }},
      axisLabel: {{ color: '#cbd5e1', fontSize: 11 }}
    }},
    series: [
      {{ name: '复盘前', type: 'bar', data: before, barGap: '10%', barWidth: 8, itemStyle: {{ color: '#475569', borderRadius: [0,3,3,0] }} }},
      {{
        name: '复盘后', type: 'bar', data: after.map((v, i) => ({{
          value: v,
          itemStyle: {{ color: deltas[i] >= 0 ? '#10b981' : '#f43f5e', borderRadius: [0,3,3,0] }}
        }})),
        barWidth: 8,
        label: {{
          show: true, position: 'right', fontSize: 10,
          formatter: p => {{
            const d = deltas[p.dataIndex];
            if (Math.abs(d) < 0.0005) return '0';
            return (d > 0 ? '+' : '') + d.toFixed(3);
          }},
          color: '#cbd5e1'
        }}
      }}
    ]
  }}, true);
}}

function selectAsset(idx) {{
  selectedIdx = idx;
  renderStrip();
  renderBacktest();
  renderWeights();
}}

renderGauges();
renderStrip();
renderBacktest();
renderWeights();
window.addEventListener('resize', () => {{
  gTp.resize(); gDir.resize(); gVol.resize(); btChart.resize(); wChart.resize();
}});
</script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    return out_path


def render_portal_index(outputs_dir: Path) -> Path:
    """Build outputs/index.html portal hub embedding the latest Forecast & Review dashboards."""
    dashboards = sorted(outputs_dir.glob("dashboard_*.html"), reverse=True)
    reviews = sorted(outputs_dir.glob("review_*.html"), reverse=True)

    latest_dash = dashboards[0].name if dashboards else ""
    latest_rev = reviews[0].name if reviews else ""
    default_src = latest_dash or latest_rev

    options_html = []
    for p in dashboards[:30]:
        options_html.append(f'<option value="{p.name}">预测 · {p.stem.replace("dashboard_", "")}</option>')
    for p in reviews[:20]:
        options_html.append(f'<option value="{p.name}">复盘 · {p.stem.replace("review_", "")}</option>')
    opts_str = "\n".join(options_html)

    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>东西方金融玄学周期量化终端</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #070b12; color: #e6edf7; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif; height: 100vh; display: flex; flex-direction: column; }}
  nav {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 14px; background: #0c1320; border-bottom: 1px solid #1f2b42; flex-wrap: wrap; }}
  .nav-left {{ display: flex; align-items: center; gap: 8px; }}
  .btn {{ background: #141d2e; color: #cbd5e1; border: 1px solid #26344d; border-radius: 6px; padding: 5px 11px; font-size: 12px; font-weight: 600; cursor: pointer; }}
  .btn.active, .btn:hover {{ background: rgba(56,189,248,.16); color: #7dd3fc; border-color: #38bdf8; }}
  select {{ background: #141d2e; color: #e2e8f0; border: 1px solid #26344d; border-radius: 6px; padding: 5px 8px; font-size: 12px; }}
  .stamp {{ font-size: 11px; color: #7f91ad; font-family: ui-monospace, monospace; }}
  iframe {{ flex: 1; width: 100%; border: none; background: #070b12; }}
</style>
</head>
<body>
  <nav>
    <div class="nav-left">
      <strong style="font-size:14px;">✦ 周期量化终端</strong>
      <button class="btn active" id="btn-dash" onclick="openFile('{latest_dash}', 'dash')" {'disabled' if not latest_dash else ''}>最新预测</button>
      <button class="btn" id="btn-rev" onclick="openFile('{latest_rev}', 'rev')" {'disabled' if not latest_rev else ''}>最新复盘</button>
      <select id="archive-sel" onchange="openFile(this.value, '')">{opts_str}</select>
    </div>
    <span class="stamp">更新 {updated}</span>
  </nav>
  <iframe id="frame" src="{default_src}"></iframe>
<script>
function openFile(file, tab) {{
  if (!file) return;
  document.getElementById('frame').src = file;
  document.getElementById('archive-sel').value = file;
  document.getElementById('btn-dash').classList.toggle('active', tab === 'dash');
  document.getElementById('btn-rev').classList.toggle('active', tab === 'rev');
}}
</script>
</body>
</html>
"""
    index_path = outputs_dir / "index.html"
    index_path.write_text(html, encoding="utf-8")
    return index_path
