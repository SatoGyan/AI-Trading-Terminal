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

## 6. Broker instrument master and contract selection

After connecting Shoonya or Zerodha in Broker Connections, choose the matching broker source in the PAPER entry form and select **Sync Instrument Master**. Shoonya NSE/NFO symbol ZIPs and Kite's authenticated CSV master are downloaded server-side, normalized and saved in PostgreSQL. Search filters by underlying, option type and NFO segment; selecting a contract fills its token, exchange-specific live-feed symbol and lot size.

Refresh the instrument master daily before trading because derivative contracts, tokens, expiry and lot sizes can change. The local synthetic data feed does not require a broker master. The live market feed still needs you to add the selected contract's subscription mapping in Market Overview.

## 7. PAPER OMS and risk defaults

The dashboard includes a persistent PAPER account and trade journal. Default local settings are:
- Starting capital: ₹100,000
- Risk per trade: 0.5% of equity, capped at ₹1,000
- Maximum daily loss: ₹5,000
- Maximum capital allocation per trade: 30%
- Maximum 3 open positions and 4 paper entries per day
- Maximum 5 lots per trade

Adjust these in backend/.env before starting the API. For automatic PAPER entries, PAPER_OPTION_STOP_LOSS_PCT=20 and PAPER_OPTION_TARGET_PCT=40 define premium-relative exits; the Risk Engine still enforces the rupee risk and capital ceilings. The UI requires manual option-premium entry, stop and target values with stop < entry < target. Use the exact option symbol received from the live feed and the current lot size from the broker contract master. Auto SL/Target exits only happen when a matching option tick reaches the backend. A disconnected feed cannot protect a position; use Paper History and manual close for local testing.

Paper positions are saved in PostgreSQL and survive application restarts. Paper order requests never call the broker order APIs.

## 8. Optional OpenAI advisory

Set `OPENAI_API_KEY` and `OPENAI_MODEL` in `backend/.env` to enable `POST /api/ai/advisory`. The endpoint reviews a pre-created deterministic signal and a supplied market context using structured output. It can return SUPPORTS, CAUTION or NO_OPINION plus reasons and risk flags. It cannot create/change a signal, set entry/stop/target/quantity, allocate capital, call a broker, or override the deterministic Risk Engine. The app still starts without an OpenAI key.

## 9. Automatic PAPER strategy

The dashboard's Strategy Automation panel includes a persistent Start/Pause control. It is disabled by default. When armed, the backend scans NIFTY 50 and BANKNIFTY only during weekdays from 09:15 to 15:30 IST, and only while a fresh authenticated Shoonya or Zerodha feed is streaming. It selects the nearest-expiry, nearest-strike option from the synced NFO master, subscribes the option token to the active socket, and waits for a fresh positive premium tick. The PAPER OMS then applies the configured premium-relative stop/target and existing deterministic risk limits. Each underlying can emit at most one signal per broker per India session date.

Start with PAPER Automation only after validating the live index feed, the synced contract master and option-premium ticks. Stop/Pause disables new signals; it does not close existing PAPER positions. For this release, run one FastAPI worker. No actual broker order is placed.

## Current boundary

The local simulator is synthetic and is not exchange data. The automated scanner currently covers the NIFTY 50 and BANKNIFTY index feeds, not every F&O stock or a top-gainers/top-losers universe. Automatic master download, holiday-calendar integration, tick/candle history replay, backtesting, multi-worker Redis fan-out and live order execution remain unimplemented. Live order execution remains disabled.
