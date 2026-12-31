# AI Trading Terminal

A local-first AI-assisted trading platform for NIFTY 50 and BANKNIFTY options, designed for Shoonya and Zerodha. The architecture keeps market data, strategy decisions, deterministic risk checks and order execution as separate services.

## Safety defaults

- `TRADING_MODE=PAPER` — paper mode is mandatory in this release.
- `LIVE_TRADING_ENABLED=false` — live order execution is not implemented.
- `DEFAULT_EXECUTION_BROKER=NONE` — neither broker is selected for execution.
- Broker OAuth tokens are encrypted before PostgreSQL persistence.
- The dashboard is protected by a server-verified password and HttpOnly session cookie.
- Local synthetic market data is explicitly labeled `SIMULATED`; it is never presented as an exchange feed.
- PostgreSQL is the durable source of truth. Redis is infrastructure for later coordination features.

## Implemented

- FastAPI backend, async SQLAlchemy, PostgreSQL migrations and Redis health check.
- Next.js 15 / React 19 dashboard with a private login gate.
- Shoonya and Zerodha OAuth login/callback flows, hashed one-time state validation and encrypted token storage.
- Broker connection status that never returns access tokens.
- Local synthetic NIFTY 50 and BANKNIFTY ticks for UI and engine development.
- Shoonya JSON touchline and Zerodha/Kite binary WebSocket adapters, incremental/full tick parsers, reconnect/backoff, one active feed manager and stale-feed status.
- Secure dashboard controls to start/stop a feed from an encrypted broker session; instrument tokens are entered from the provider instrument master.
- Deterministic Open=Low → CE / Open=High → PE strategy evaluator with one-signal-per-symbol/day protection.
- Deterministic lot sizing and risk checks with max trade risk, max daily loss, capital cap, open-position/trade-count limits and AI-confidence-only size scaling.
- Daily Shoonya NFO/NSE ZIP and Zerodha/Kite CSV instrument-master sync, indexed option-contract search and contract picker.
- Optional OpenAI Responses API advisory endpoint using structured output; advisory-only, never an order or a risk override.
- Persistent PostgreSQL PAPER OMS with open/close journal, auto premium SL/Target exits on matching option ticks, capital reservation and realized/unrealized P&L.
- Dashboard paper account summary, manual PAPER entry and position/history panels.
- Market-data status/snapshot REST endpoints and adapter/risk/strategy parser tests.
- Pytest, Ruff, TypeScript and production-build CI.

## Not yet enabled

- Automatic scheduled daily instrument sync and market-wide F&O universe scanner.
- Market-open strategy scheduler and autonomous signal-to-paper-entry orchestration.
- Live order placement, modification or cancellation.

A broker OAuth session is separate from live-feed readiness: the Market Overview must show a connected/streaming state and fresh ticks. The WebSocket adapters are protocol implementations with parser tests; real broker connectivity still depends on your valid account session, correct instrument tokens, broker permissions and network. No order placement is wired to these market feeds.

## Local setup (Windows)

Requirements: Python 3.12+, Node.js 20+, Docker Desktop with Compose, and Git.

1. Clone the repository and open its folder:
   ```powershell
   git clone https://github.com/SatoGyan/AI-Trading-Terminal.git
   cd AI-Trading-Terminal
   ```
2. Create the local environment files:
   ```powershell
   Copy-Item backend/.env.example backend/.env
   Copy-Item frontend/.env.example frontend/.env.local
   ```
3. Start PostgreSQL and Redis:
   ```powershell
   docker compose up -d postgres redis
   ```
4. Install and migrate the backend:
   ```powershell
   cd backend
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -e ".[dev]"
   alembic upgrade head
   uvicorn app.main:app --reload --port 8020
   ```
5. In a second terminal, install and run the frontend:
   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```
6. Open `http://localhost:3000`. The example backend env enables the local `SIMULATED` feed. Synthetic values are marked DEMO and are not real market prices.

For macOS/Linux, activate the virtual environment with `source .venv/bin/activate`.

## Local environment and broker credentials

The example frontend dashboard password and session secret are blank by design. Set `DASHBOARD_ACCESS_PASSWORD` and a random `APP_SESSION_SECRET` (at least 32 characters) in `frontend/.env.local` before signing in. Set matching `ADMIN_API_TOKEN` and `BACKEND_ADMIN_TOKEN` values, plus a Fernet key, in backend/frontend server environments before using broker OAuth.

Actual broker API keys are optional for the simulator and must only be added to local server-side environment files. Never commit real credentials or paste them into chat. Shoonya also requires the backend's static public egress IP to be whitelisted with the broker.

See [Broker OAuth setup](docs/BROKER_OAUTH_SETUP.md) and [Local development](docs/LOCAL_DEVELOPMENT.md) for details.

## Verification

From `backend/`: `ruff check app tests`, `alembic upgrade head`, and `pytest -q`.

From `frontend/`: `npx tsc --noEmit` and `npm run build`.

This software is an engineering project, not investment advice or a guarantee of trading performance. Do not enable real-money execution based on a successful build or simulated data.
