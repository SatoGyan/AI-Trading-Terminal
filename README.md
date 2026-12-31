# AI Trading Terminal

A local-first AI-assisted NIFTY 50 and BANKNIFTY options research terminal for Shoonya and Zerodha, with deterministic strategy evaluation, risk-gated PAPER entries and optional OpenAI advisory.

## Safety defaults

- `TRADING_MODE=PAPER`; the backend rejects LIVE mode.
- `LIVE_TRADING_ENABLED=false`; no broker order placement, modification or cancellation is implemented.
- `DEFAULT_EXECUTION_BROKER=NONE`.
- Broker OAuth tokens are encrypted before PostgreSQL persistence.
- Dashboard authentication uses a server-verified password and HttpOnly session cookie.
- Synthetic market data is clearly marked SIMULATED/DEMO and is never accepted by automated strategy scanning.
- PostgreSQL is the durable source of truth.

## Implemented

- FastAPI backend, Next.js dashboard, PostgreSQL/Alembic and Redis health infrastructure.
- Shoonya and Zerodha OAuth, encrypted session storage and protected frontend-to-backend proxy routes.
- Shoonya JSON and Zerodha Kite binary WebSocket feeds, reconnect handling, stale-feed detection and dynamic option-token subscriptions.
- Kite CSV and Shoonya NSE/NFO ZIP instrument-master import, search and contract selection.
- Deterministic Open=Low → BUY_CE / Open=High → BUY_PE strategy evaluator.
- Persistent IST strategy automation for NIFTY 50 and BANKNIFTY, weekday scan window 09:15–15:30 IST.
- Automatic nearest-expiry / nearest-strike option selection from the synced NFO master.
- Persistent daily signal journal and automatic subscription of the selected option contract.
- Signal-to-PAPER entry flow: waits for a fresh positive option premium tick, then uses the existing deterministic Risk Engine and PAPER OMS.
- Premium-relative auto PAPER exits (default 20% stop / 40% target), capital reservation, trade limits, P&L and PostgreSQL journal.
- Dashboard Start/Pause automation controls, scheduler/feed status and recent signal history.
- Optional structured OpenAI advisory that cannot alter signals, risk or orders.

## Automation safety and scope

The scheduler runs continuously but is **disabled by default**. Click **Start PAPER Automation** in the dashboard to arm it. It scans only while an authenticated Shoonya or Zerodha market feed is streaming with fresh ticks, during weekdays between 09:15 and 15:30 IST. It uses synced NFO instrument data, dynamically subscribes the chosen option and waits for a matching live premium tick before creating a PAPER position. A stale/disconnected feed blocks new entries.

It currently scans only the NIFTY 50 and BANKNIFTY index feeds. It is not yet a market-wide F&O scanner or top-gainers/top-losers scanner. It does not submit orders to a broker.

## Not yet implemented

- Live broker order placement, modification, cancellation or reconciliation.
- Automated daily instrument-master download and NSE holiday-calendar integration.
- Tick/candle history persistence, replay and historical backtesting.
- Distributed/multi-worker scanner lease and Redis fan-out. Run one FastAPI worker for this release.
- Market-wide F&O stock universe scanning and top-gainers/top-losers scanning.

A PAPER stop/target is processed only when the backend receives the matching option tick. A stale or disconnected feed cannot guarantee an exit. Do not treat PAPER positions as real-money risk protection.

## Local setup (Windows)

Requirements: Python 3.12+, Node.js 20+, Docker Desktop with Compose and Git.

1. Clone and open:
   ```powershell
   git clone https://github.com/SatoGyan/AI-Trading-Terminal.git
   cd AI-Trading-Terminal
   Copy-Item backend/.env.example backend/.env
   Copy-Item frontend/.env.example frontend/.env.local
   ```
2. Start infrastructure:
   ```powershell
   docker compose up -d postgres redis
   ```
3. Install/migrate/start backend:
   ```powershell
   cd backend
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -e ".[dev]"
   alembic upgrade head
   uvicorn app.main:app --reload --port 8020
   ```
4. In a second PowerShell terminal:
   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```
5. Open `http://localhost:3000`.

Configure `DASHBOARD_ACCESS_PASSWORD` and `APP_SESSION_SECRET` in `frontend/.env.local`. Configure matching `ADMIN_API_TOKEN` / `BACKEND_ADMIN_TOKEN`, `BROKER_TOKEN_ENCRYPTION_KEY` and provider credentials in backend/frontend server-only environments as described in `docs/BROKER_OAUTH_SETUP.md`. Never commit environment files or share credentials in chat.

Automation defaults in `backend/.env`:
- `PAPER_OPTION_STOP_LOSS_PCT=20`
- `PAPER_OPTION_TARGET_PCT=40`
- `STRATEGY_SCAN_INTERVAL_SECONDS=2`

Sync the broker instrument master before each session. Validate fresh index and option ticks before arming PAPER Automation. Synthetic feed values are for interface development only.

## Verification

Backend: `ruff check app tests`, `alembic upgrade head`, `pytest -q`.

Frontend: `npx tsc --noEmit`, `npm run build`.

This is a software engineering and paper-trading research tool, not investment advice or a guarantee of trading performance.
