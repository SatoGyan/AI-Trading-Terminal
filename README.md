# AI Trading Terminal

A local-first Zerodha Kite market-data and PAPER options research terminal. It scans the synced F&O universe, ranks the top 20 gainers and losers, evaluates deterministic Open=Low / Open=High setups, and routes approved entries into a persistent PAPER OMS.

## Safety defaults

- TRADING_MODE=PAPER; the backend rejects LIVE mode.
- LIVE_TRADING_ENABLED=false; no broker order placement, modification, cancellation or reconciliation is implemented.
- DEFAULT_EXECUTION_BROKER=NONE.
- Zerodha OAuth tokens are encrypted before PostgreSQL persistence.
- Dashboard authentication uses a server-verified password and HttpOnly session cookie.
- Synthetic market data is clearly labelled SIMULATED/DEMO and is never accepted by automated strategy scanning.
- PostgreSQL is the durable source of truth.

## Implemented

- FastAPI backend, Next.js dashboard, PostgreSQL/Alembic and Redis health infrastructure.
- Zerodha Kite OAuth, encrypted session storage and protected frontend-to-backend proxy routes.
- Kite binary WebSocket feed, reconnect handling, stale-feed detection and dynamic option-token subscriptions.
- Kite authenticated CSV instrument-master import, F&O universe mapping, search and option contract selection.
- Persistent IST scheduler with Dashboard Start/Pause controls.
- Top 20 F&O gainers and top 20 F&O losers ranking from fresh NSE equity/index ticks.
- Deterministic Open=Low -> BUY_CE / Open=High -> BUY_PE strategy evaluation on ranked movers.
- Automatic nearest-expiry / nearest-strike option selection from the synced NFO master.
- Automatic option-token subscription and persistent daily signal journal.
- Signal-to-PAPER workflow: waits for a fresh positive option premium tick, then uses the deterministic Risk Engine and PAPER OMS.
- Premium-relative PAPER stop/target (default 20% / 40%), contract tick-size rounding, capital reservation, trade limits, P&L and PostgreSQL journal.
- Dashboard status for F&O universe size, fresh quotes, scan reason, top gainers, top losers and recent signals.
- Optional structured OpenAI advisory that cannot alter signals, risk or orders.

## How the scanner works

1. Sync the current Zerodha instrument master. The application derives NSE cash/index tokens for underlyings with current NFO CE/PE contracts.
2. Connect the Zerodha WebSocket using the auto-loaded subscription list. Kite has a 3,000-instrument WebSocket subscription limit; the app validates the limit before connecting.
3. Explicitly arm Start PAPER Automation in the dashboard. It is disabled by default.
4. During weekdays from 09:15 to 15:30 IST, the scanner requires a fresh streaming feed, ranks fresh F&O universe quotes by percentage change, selects up to 20 gainers and 20 losers, then checks Open=Low / Open=High conditions.
5. A qualifying signal selects a matching option from the synced NFO master, subscribes that token and waits for a fresh positive premium tick.
6. The Risk Engine enforces rupee-risk, capital and trade-count limits before the PAPER OMS creates a position.

No signal is manufactured. A zero-signal scan can be correct when no top mover meets the strict Open=Low / Open=High rule. The Strategy Automation panel shows the latest scan reason and quote coverage to distinguish this from missing feed subscriptions or an unsynced master.

## Current boundaries

- The automated universe is limited to underlyings that have current CE/PE contracts in the synced Zerodha NFO master and a matching NSE cash/index instrument.
- Daily instrument-master sync is manual; sync before the session. Automated daily download and NSE holiday-calendar integration are not implemented.
- Scan window uses weekdays and IST clock time; it does not yet incorporate the official NSE holiday calendar.
- Market tick/candle history persistence, replay and historical backtesting are not implemented.
- Multi-worker/distributed scanner lease and Redis fan-out are not implemented. Run one FastAPI worker.
- Live broker order placement, modification, cancellation, broker-side reconciliation and live execution are not implemented.

A PAPER stop/target is processed only when the backend receives the matching option tick. A stale or disconnected feed cannot guarantee an exit. Do not treat PAPER positions as real-money risk protection.

## Local setup (Windows)

Requirements: Python 3.12+, Node.js 20+, Docker Desktop with Compose and Git.

1. Clone and prepare:
   - git clone https://github.com/SatoGyan/AI-Trading-Terminal.git
   - cd AI-Trading-Terminal
   - Copy-Item backend/.env.example backend/.env
   - Copy-Item frontend/.env.example frontend/.env.local
2. Start infrastructure with: docker compose up -d postgres redis
3. Install, migrate and start backend:
   - cd backend
   - py -3.12 -m venv .venv
   - .venv activation: .\.venv\Scripts\Activate.ps1
   - python -m pip install --upgrade pip
   - pip install -e ".[dev]"
   - alembic upgrade head
   - uvicorn app.main:app --reload --port 8020
4. In a second PowerShell terminal, run npm ci and npm run dev from frontend.
5. Open http://localhost:3000.

Configure DASHBOARD_ACCESS_PASSWORD and APP_SESSION_SECRET in frontend/.env.local. Configure matching ADMIN_API_TOKEN / BACKEND_ADMIN_TOKEN, BROKER_TOKEN_ENCRYPTION_KEY, ZERODHA_API_KEY and ZERODHA_API_SECRET in their server-only environments. Never commit environment files or share credentials in chat.

Automation defaults in backend/.env:
- PAPER_OPTION_STOP_LOSS_PCT=20
- PAPER_OPTION_TARGET_PCT=40
- STRATEGY_SCAN_INTERVAL_SECONDS=2

Sync the Zerodha instrument master, refresh F&O token mappings and reconnect the live feed before arming PAPER Automation. Synthetic feed values are for interface development only.

## Verification

Backend: ruff check app tests, alembic upgrade head, pytest -q.
Frontend: npx tsc --noEmit, npm run build.

This is a software engineering and paper-trading research tool, not investment advice or a guarantee of trading performance.
