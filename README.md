# 东西方金融玄学周期量化系统 (Astro-Quant System)

全自动化「**每日分析 → 纯可视化交互面板 → 邮件自动推送 → 周/月/年复盘自学习**」量化系统，同时支持 **本机 Antigravity 定时自动化** 与 **GitHub Actions 24/7 云端远程自动化 + GitHub Pages**。

## 目录结构

```text
astro-quant-system/
├── run.py                           # 统一执行入口 (forecast / review / check-tz-gate)
├── config/assets.py                 # 五大标的基因锚点 (^GSPC, ^NDX, GC=F, BTC-USD, CL=F)
├── src/
│   ├── eastern_calendar.py          # lunar-python 东方干支/节气/建除/星宿/十二消息卦/奇门局
│   ├── western_ephemeris.py         # pyswisseph 瑞士星历(行星相位/逆行停滞/日月食/月空亡VOC/本命过境)
│   ├── market_data.py               # yfinance + Binance/Stooq 备用源 + ATR/52周分位 + NYSE 交易日历
│   ├── memory_store.py              # memory/weights.json, learned_rules.json, predictions/, review_log.jsonl
│   ├── scoring_engine.py            # 多周期共振评分与 52 周反身性修正引擎
│   ├── reviewer.py                  # 周/月/年实盘对账与因子权重自学习更新 (lr=0.05, [0.1, 2.5])
│   ├── dashboard_renderer.py        # 单文件深色 ECharts 交互面板 (零冗长文本) + 门户 index.html
│   └── notifier.py                  # Gmail / SMTP 信号卡片 + 页面链接与 HTML 附件推送
├── data/                            # 每次运行落盘的原始历法/星历/行情 JSON
├── memory/                          # 持久化权重、避坑规则、预测快照、复盘日志
├── outputs/                         # 生成的 dashboard_*.html、review_*.html 与 index.html
└── .github/workflows/               # GitHub Actions 远程云端定时 + GitHub Pages 部署
```

## 快速命令（本地）

```bash
# 每日预测（默认晚 18:00 后自动面向次日）
.venv/bin/python run.py forecast --period daily --notify

# 指定周期预测（weekly / monthly / yearly）
.venv/bin/python run.py forecast --period weekly
.venv/bin/python run.py forecast --period monthly --date 2027-01-01

# 自动周期复盘（仅在周五/月末/年末美股收盘日触发，支持 --type weekly|monthly|yearly --force）
.venv/bin/python run.py review --type auto --notify
```

## 配置 Gmail / SMTP 邮件推送

1. 前往 Google 账号安全中心，开启两步验证后生成 16 位 **App Password（应用专用密码）**。
2. **本地运行**：复制 `.env.example` 为 `.env`，填入 `SMTP_USER`、`SMTP_PASS`、`EMAIL_TO`（以及可选的 `PAGES_BASE_URL`）。
3. **云端运行（GitHub Actions）**：在 GitHub 仓库的 `Settings → Secrets and variables → Actions` 中新增：
   - `SMTP_USER`：发件 Gmail 地址
   - `SMTP_PASS`：16 位应用专用密码
   - `EMAIL_TO`：收件邮箱地址
   - `SMTP_HOST`（可选，默认 `smtp.gmail.com`）
   - `SMTP_PORT`（可选，默认 `465`）
   - `PAGES_BASE_URL`（可选，默认自动拼接 `https://<user>.github.io/<repo>`）

## 启用 GitHub Actions 远程 24/7 自动化 + GitHub Pages

```bash
cd astro-quant-system
git init -b main
git add .
git commit -m "feat: initialize astro-quant system"
git remote add origin https://github.com/<你的用户名>/<你的仓库名>.git
git push -u origin main
```

然后在 GitHub 仓库打开：
1. `Settings → Pages → Build and deployment → Source` 选择 **GitHub Actions**。
2. `Settings → Actions → General → Workflow permissions` 勾选 **Read and write permissions**。
3. 在 `Actions` 页面可随时点击 **Run workflow** 立即云端实测。

## 定时触发计划（America/Vancouver 温哥华时间）

| 任务 | 触发时间 | 说明 |
| :--- | :--- | :--- |
| **每日分析** | 每日 `22:00` PT | 面向次日（及未来14日变盘窗）生成交互面板并推送邮件（周日晚同步更新周度展望） |
| **周期复盘** | 周五 / 月末 / 年末美股交易日 `17:00` PT | 实盘对账、更新 `weights.json` & `learned_rules.json`、生成复盘进化面板并推送邮件 |
