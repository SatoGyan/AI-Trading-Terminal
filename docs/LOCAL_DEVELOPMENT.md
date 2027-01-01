# Local development

This guide is for running the Zerodha-only AI Trading Terminal on a Windows PC without creating a cloud server.

## Requirements

- Windows 10/11
- Python 3.12
- Node.js 20 or newer
- Docker Desktop with Docker Compose
- Git

## 1. Prepare environment files

From the repository root:

    Copy-Item backend/.env.example backend/.env
    Copy-Item frontend/.env.example frontend/.env.local

Keep MARKET_DATA_MODE=SIMULATED only when you want to preview the local demo feed. These synthetic values are labelled DEMO and are never accepted as automated strategy inputs.

Generate a dashboard session secret:

    python -c "import secrets; print(secrets.token_urlsafe(48))"

Put it in APP_SESSION_SECRET in frontend/.env.local. Generate the broker-token encryption key:

    cd backend
    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    cd ..

Use the output as BROKER_TOKEN_ENCRYPTION_KEY in backend/.env. Set a separate strong random value as ADMIN_API_TOKEN and copy the same value to BACKEND_ADMIN_TOKEN in frontend/.env.local.

## 2. Start infrastructure

    docker compose up -d postgres redis
    docker compose ps

## 3. Start FastAPI backend

    cd backend
    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -e ".[dev]"
    alembic upgrade head
    uvicorn app.main:app --reload --port 8020

Backend health: http://localhost:8020/api/health
Market status: http://localhost:8020/api/market/status
API docs: http://localhost:8020/docs

## 4. Start Next.js frontend

In a second PowerShell terminal:

    cd frontend
    npm ci
    npm run dev

Open http://localhost:3000, sign in and verify the local feed is clearly labelled SIMULATED/DEMO until Zerodha is connected.

## 5. Zerodha OAuth and feed

Set ZERODHA_API_KEY and ZERODHA_API_SECRET in the backend environment, configure the matching admin token and Fernet key, and register the exact callback URL from BROKER_OAUTH_SETUP.md.

After connecting Zerodha:
1. Click Sync Instrument Master in PAPER Trading & Risk.
2. In Market Overview, refresh the F&O token list. The application loads index and NSE cash tokens mapped to all current NFO CE/PE underlyings.
3. Click Connect Zerodha Live Feed. The WebSocket limit is 3,000 instruments.
4. Confirm STREAMING and fresh quote timestamps.

Never commit .env or .env.local. Never paste OTPs, API secrets or access tokens into chat.

## 6. Strategy Automation and Top F&O Movers

Automation is disabled by default. After the instrument master is synced and the complete Zerodha F&O feed is streaming, click Start PAPER Automation. The backend scans on weekdays from 09:15 to 15:30 IST, ranks up to 20 F&O gainers and 20 losers using fresh NSE equity/index ticks, and evaluates:

- Open=Low -> BUY CE
- Open=High -> BUY PE

A signal is not guaranteed every day. The rule is strict. The dashboard shows F&O universe size, fresh quote count, ranked movers and the last scan reason. If it says feed subscriptions are missing, refresh the token list and reconnect Zerodha with the complete F&O list.

The scanner chooses the nearest-expiry, nearest-strike option from the synced NFO master, adds that option token to the live socket, and waits for a fresh premium tick before applying Risk Engine and PAPER OMS checks. PAPER premium stop/target defaults are 20% / 40%. Risk caps can reject a position even when a strategy signal exists.

Stop/Pause prevents new automated signals; it does not close existing PAPER positions. A PAPER SL/Target is processed only on the next matching option tick, so a disconnected feed cannot guarantee an exit. Run one FastAPI worker.

## 7. PAPER OMS and limits

Defaults in backend/.env:
- Starting capital: ₹100,000
- Risk per trade: 0.5%, capped at ₹1,000
- Maximum daily loss: ₹5,000
- Maximum allocation: 30%
- Maximum 3 open positions and 4 entries per day
- Maximum 5 lots per trade
- Automatic PAPER premium SL/Target: 20% / 40%

No PAPER request calls a broker order endpoint. The repository does not implement live order placement or reconciliation.

## 8. Optional OpenAI advisory

Set OPENAI_API_KEY and OPENAI_MODEL in backend/.env. The advisory reviews deterministic signals only and cannot set entries, exits, quantities, risk or orders.

## Remaining boundaries

Daily instrument-master sync is manual; the official NSE holiday calendar, history persistence/replay, historical backtesting and multi-worker Redis coordination are not implemented. The scanner ranks the current synced Zerodha F&O universe; a qualifying signal is data-dependent and not guaranteed.
