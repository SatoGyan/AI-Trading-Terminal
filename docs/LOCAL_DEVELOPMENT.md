# Local development

This guide is for running the repository on a Windows PC without creating a cloud server.

## Requirements

- Windows 10/11
- Python 3.12
- Node.js 20 or newer
- Docker Desktop with Docker Compose enabled
- Git

## 1. Prepare environment files

From the repository root:

```powershell
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env.local
```

Keep `MARKET_DATA_MODE=SIMULATED` in `backend/.env` to run the local demo feed. The values are intentionally synthetic, clearly marked DEMO, and must not be used as trading signals.

Create private dashboard secrets. For example, use a password manager for `DASHBOARD_ACCESS_PASSWORD` and generate a session secret with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the generated value into `APP_SESSION_SECRET` in `frontend/.env.local`.

Generate the broker-token encryption key:

```powershell
cd backend
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
cd ..
```

Use the output for `BROKER_TOKEN_ENCRYPTION_KEY` in `backend/.env`. Configure a separate strong random value as `ADMIN_API_TOKEN` in `backend/.env` and copy exactly the same value to `BACKEND_ADMIN_TOKEN` in `frontend/.env.local`.

Broker credentials and OpenAI API credentials are not required to start the app or view the synthetic local feed.

## 2. Start infrastructure

```powershell
docker compose up -d postgres redis
docker compose ps
```

## 3. Start the FastAPI backend

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8020
```

Backend health: `http://localhost:8020/api/health`

Readiness: `http://localhost:8020/api/system/status`

Market data status: `http://localhost:8020/api/market/status`

Market snapshot: `http://localhost:8020/api/market/snapshot`

API docs: `http://localhost:8020/docs`

## 4. Start the Next.js frontend

Open a second PowerShell terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`, sign in with the dashboard password you configured, and check the Market Overview. The feed label must say `SIMULATED / DEMO`.

## 5. Optional broker OAuth and live market data

Broker login is optional for local UI and simulator checks. To test OAuth, configure broker API credentials, matching backend/frontend admin tokens and the Fernet key. Register the exact callback URLs documented in [BROKER_OAUTH_SETUP.md](BROKER_OAUTH_SETUP.md).

After OAuth succeeds, the Market Overview panel can start a Shoonya or Kite WebSocket feed. You must supply valid current instrument identifiers from the broker instrument master:
- Shoonya: `EXCHANGE|TOKEN`, such as `NSE|<token>`.
- Kite: `instrument_token:SYMBOL`, such as `<token>:NIFTY 50`.

The adapters authenticate and reconnect automatically, restore subscriptions, merge Shoonya incremental updates and parse Kite binary quote packets. The UI shows CONNECTED before the first tick, STREAMING when ticks arrive, and STALE after 15 seconds without a tick. Market data is not order execution.

Never commit `.env` or `.env.local`. Never paste OTPs, API secrets or access tokens into chat.

## Current boundary

The local simulator is synthetic and is not exchange data. A real live-feed test requires your broker API session, account permissions and correct instrument tokens. Strategy evaluation and risk calculations are deterministic code modules; automated market-wide scanning, persistent paper OMS, AI advisory and live order execution are not yet complete. Live order execution remains disabled.
