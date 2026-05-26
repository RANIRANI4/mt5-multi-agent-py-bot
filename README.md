# MT5 Multi-Agent Trading Bot

A modular multi-agent algorithmic trading bot for MetaTrader 5 covering Forex, indices and crypto. Defaults to **paper trading**. Real orders require three explicit safety locks **and** a real MT5 account — no accidental live trading.

> ⚠️ **Risk warning.** This software is provided for educational and research purposes. Algorithmic trading carries substantial risk of loss. Nothing in this code is investment advice, and no strategy here is guaranteed to be profitable. Backtest results are not predictive of future performance. Use a demo account first. You are responsible for any orders placed with your broker.

---

## Architecture

The bot is organised as cooperating agents coordinated by a supervisor:

```
Supervisor
   ├── Market Data Agent       → MT5 candles, ticks, spread, symbol resolution
   ├── Technical Analysis Agent → Multi-TF indicators, trend, structure
   ├── Strategy Agent           → Combines strategies, emits a single Signal
   ├── Risk Agent  ⭐            → Sizes lots, enforces limits, gate before any order
   ├── Execution Agent          → Paper by default; real only with locks satisfied
   ├── Portfolio Agent          → Account state, exposure, drawdown
   ├── Learning Agent           → Daily reports, winrate, profit factor
   └── (optional) News + Sentiment agents
```

Layout:

```
mt5-multi-agent-bot/
├── app/
│   ├── main.py            # FastAPI app
│   ├── config.py          # Settings + safety locks
│   ├── db.py / models.py  # SQLAlchemy
│   ├── logger.py          # loguru with secret redaction
│   ├── schemas.py         # Pydantic contracts
│   ├── agents/            # 9 agents
│   ├── services/          # MT5 connector (+ mock), indicators, paper, backtest
│   ├── strategies/        # trend_following, breakout, mean_reversion, scalping...
│   ├── api/               # FastAPI routes
│   └── tests/             # pytest
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## 1. Install Python

Python 3.11 or newer.

```bash
python --version  # ≥ 3.11
```

## 2. Install MetaTrader 5

The official `MetaTrader5` Python package is **Windows-only**. On Linux/macOS, the bot runs in **mock mode** with synthetic candles — sufficient for development, tests, and backtests of the in-mock data.

For real MT5 connectivity:
1. Install the MT5 desktop terminal from your broker on a Windows machine or Windows VPS.
2. Log in to your **demo** account first.
3. `pip install MetaTrader5` on that machine.
4. Set `USE_MT5_MOCK=false` in your `.env`.

## 3. Configure a demo account

In the MT5 terminal: *File → Open an Account → choose your broker → Demo Account*. Note the login number, password and server name.

## 4. Configure `.env`

```bash
cp .env.example .env
# edit .env with your MT5 demo credentials
```

Important variables:

```
MT5_LOGIN=12345678
MT5_PASSWORD=********
MT5_SERVER=YourBroker-Demo
MT5_PATH=                  # optional, only if MT5 is in a non-default path

REAL_TRADING_ENABLED=false # keep false
CONFIRM_REAL_TRADING=false # keep false
MT5_ACCOUNT_MODE=demo      # keep demo

USE_MT5_MOCK=true          # set false ONLY on a Windows host with MT5
```

## 5. Launch the API (Docker)

```bash
docker compose up --build
```

This starts Postgres, Redis and the API on port 8000.

Visit:
- **http://localhost:8000/dashboard** — live trading console
- http://localhost:8000/health
- http://localhost:8000/docs (Swagger UI)

The dashboard is a single-file React app (CDN, no build step) served by FastAPI. It auto-refreshes every 5 seconds and lets you start/pause/stop the bot, close positions, and inspect signals, trades, risk events and daily performance.

## 6. Launch the bot loop

Either via API:

```bash
curl -X POST http://localhost:8000/bot/start
curl http://localhost:8000/bot/status
```

Or by running the API process directly:

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The supervisor runs in a background thread inside the API process. Cycle interval is `BOT_INTERVAL_SECONDS`.

## 7. Run a backtest

```bash
curl -X POST http://localhost:8000/backtest \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "EURUSD",
    "timeframe": "M15",
    "strategy": "trend_following",
    "start_date": "2024-01-01",
    "end_date": "2024-12-31",
    "initial_balance": 10000
  }'
```

Returns winrate, profit factor, expectancy, max drawdown, etc.

## 8. Going from paper to real (don't rush this)

The execution agent refuses to place real orders unless **all** of the following are true:

| Condition                       | Source                                  |
|---------------------------------|-----------------------------------------|
| `REAL_TRADING_ENABLED=true`     | `.env`                                  |
| `CONFIRM_REAL_TRADING=true`     | `.env`                                  |
| `MT5_ACCOUNT_MODE=real`         | `.env`                                  |
| `USE_MT5_MOCK=false`            | `.env` (must be a Windows host)         |
| MT5 reports a real account      | broker — checked at connect time        |
| Signal approved by Risk Agent   | runtime, per signal                     |

If any one fails, the order silently degrades to paper and a high-severity `RiskEvent` is recorded. You should:
1. Run several weeks profitably on demo + paper.
2. Review `GET /risk` and `GET /performance/by_strategy`.
3. Only then flip the three flags one at a time, restart the API, and verify `GET /bot/status` shows `"mode": "REAL"` before placing your first live trade.

## 9. Tests

```bash
pip install -r requirements.txt
pytest app/tests -v
```

Sortie attendue : **16 tests passés**. Couvre la position sizing, le Risk Agent, l'Execution Agent (verrous de sécurité) et un cycle complet de la Strategy Agent sur données mock.

## 10. Publier sur GitHub

Le projet est prêt à être publié. Un script interactif fait tout :

```bash
# 1) Crée un dépôt vide sur https://github.com/new
#    (ne coche PAS "Add a README" / "Add .gitignore" / "Add a license"
#     pour éviter les conflits de merge)
# 2) Lance :
./push_to_github.sh git@github.com:TON_USER/mt5-multi-agent-bot.git
# ou en HTTPS :
./push_to_github.sh https://github.com/TON_USER/mt5-multi-agent-bot.git
```

Le script :
- initialise un dépôt git si nécessaire,
- configure `user.name` et `user.email` s'ils manquent,
- vérifie que `.env` n'est pas trackée (présence détectée → demande de confirmation),
- crée un premier commit propre,
- pousse sur `main`.

Une fois publié, GitHub Actions lancera automatiquement la suite de tests à chaque push (config dans `.github/workflows/tests.yml`).

## 11. API surface

| Method | Path                       | Purpose                              |
|--------|----------------------------|--------------------------------------|
| GET    | `/health`                  | Service + safety-lock status         |
| GET    | `/symbols`                 | Configured + resolved symbols        |
| GET    | `/symbols/{base}`          | Resolve a single symbol              |
| GET    | `/account`                 | Balance, equity, mode                |
| GET    | `/positions`               | Open positions                       |
| POST   | `/positions/{ticket}/close`| Close a position                     |
| GET    | `/signals`                 | Recent signals                       |
| GET    | `/trades`                  | Trade history                        |
| GET    | `/risk`                    | Risk events                          |
| GET    | `/performance/daily`       | Today's metrics                      |
| GET    | `/performance/by_strategy` | Per-strategy metrics                 |
| POST   | `/backtest`                | Run a backtest                       |
| POST   | `/bot/start` `/stop` `/pause` `/resume` | Lifecycle              |
| GET    | `/bot/status`              | Live mode + running state            |

## Safety notes — what this bot will NOT do

- It will **not** place a real order without all three locks **and** a real broker account.
- It will **not** promise gains, in code or in logs.
- It will **not** auto-tune strategies in production without human approval (the Learning Agent only reports).
- It will **not** use an LLM to decide a trade — at most to classify news impact, if you wire it in.
- It will **not** trade past your daily or weekly loss limit — the supervisor pauses itself.

If you find a way around any of these, treat it as a bug and report it.

---

## Phased roadmap

- **Phase 1 (done):** MT5 connector + mock, market data, indicators, Risk Agent, paper trading.
- **Phase 2 (done):** Strategy Agent with trend following + breakout + mean reversion + scalping, DB, API.
- **Phase 3 (done):** Backtest, Portfolio Agent, Learning Agent.
- **Phase 4 (done):**
  - Real execution path wired (locked behind the 3-key safety check); real trades are persisted to the DB and reconciled with MT5 every cycle via `sync_real_positions`.
  - News filter pulls Forex Factory's public weekly XML (cached in Redis for 1h, fails open on outage). Symbols are mapped to relevant currencies so a USD high-impact event blocks EURUSD/USDJPY/XAU/US-indices simultaneously.
  - Live dashboard at `/dashboard` (single-file React via CDN, no build step) showing equity, day PnL, winrate, profit factor, open positions, recent signals, risk events and trade history, with start/pause/resume/stop controls.
#   m t 5 - m u l t i - a g e n t - p y - b o t  
 # mt5-multi-agent-py-bot
