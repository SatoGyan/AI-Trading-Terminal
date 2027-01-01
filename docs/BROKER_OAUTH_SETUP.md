# Zerodha Kite OAuth setup

## What is implemented

- Protected FastAPI endpoints to start Kite login and complete the request-token callback.
- Next.js server-side proxy routes. The backend admin token stays in server environment variables and is never exposed to browser JavaScript.
- Short-lived HttpOnly, SameSite=Lax cookie for the OAuth state round-trip.
- Database-backed, hashed, one-time state record consumed by the backend callback.
- Kite redirect_params carries state=<random-value> through the redirect.
- Access tokens are encrypted with Fernet before PostgreSQL persistence.
- Dashboard connection status uses a server-side proxy and never returns access tokens.

No order placement, modification, cancellation, broker-side reconciliation or live execution is implemented. The platform is PAPER-only.

## 1. Backend environment

Set these values in backend/.env (do not commit real values):

- ADMIN_API_TOKEN: long random secret used only for trusted server-to-server calls.
- BROKER_TOKEN_ENCRYPTION_KEY: Fernet key; generate once with:
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
- ZERODHA_API_KEY and ZERODHA_API_SECRET.

Keep TRADING_MODE=PAPER, LIVE_TRADING_ENABLED=false and DEFAULT_EXECUTION_BROKER=NONE.

## 2. Frontend server environment

Configure the private dashboard gate in frontend/.env.local:

- DASHBOARD_ACCESS_PASSWORD: strong, unique password.
- APP_SESSION_SECRET: random secret with at least 32 characters.

Set:
- BACKEND_API_URL: backend API base ending in /api, for example http://localhost:8020/api.
- BACKEND_ADMIN_TOKEN: exactly the same secret as backend ADMIN_API_TOKEN.

Do not prefix either value with NEXT_PUBLIC_; they are server-only secrets.

## 3. Register the callback URL

Register the exact Next.js callback URL in the Kite Connect developer console:

- Local development: http://localhost:3000/api/brokers/zerodha/callback when the Kite app configuration permits a local callback.
- HTTPS deployment: https://<your-frontend-host>/api/brokers/zerodha/callback.

The URL, scheme, path and case must match the Kite app configuration.

Kite login uses v=3 and api_key. The app adds a URL-encoded redirect_params=state=<random-value>. The callback state must match the HttpOnly cookie and the one-time PostgreSQL record before the backend exchanges the request_token.

## 4. Migrate and connect

Run from the backend directory:

    alembic upgrade head

Then start PostgreSQL, Redis, FastAPI and Next.js. Open Broker Accounts -> Connect Zerodha, complete login on the Kite-hosted page and refresh the dashboard. A successful exchange shows an active session and expiry.

## 5. Start Zerodha market data

After OAuth succeeds:
1. Open Market Overview.
2. The dashboard loads the NIFTY 50/NIFTY BANK tokens and all mapped NSE cash tokens for current NFO CE/PE underlyings from the synced master.
3. Click Connect Zerodha Live Feed.
4. Wait for fresh ticks and confirm STREAMING.

The Kite WebSocket supports up to 3,000 instruments per connection. The app rejects a larger subscription list rather than silently dropping entries. A stale feed (no received tick for more than 15 seconds) is marked STALE. REST status reflects tick receipt, not just the stored OAuth session.

## 6. Security and limitations

- Broker status and login/callback endpoints require X-Admin-Token.
- The frontend proxy holds the admin token only in server environment variables.
- OAuth state is hashed in PostgreSQL, expires after ten minutes and is consumed once.
- Callback errors do not echo the broker token or raw request token.
- There is no logout/revoke endpoint in this release.
- Sync the instrument master daily; derivatives and tokens change.
- A stored OAuth token does not prove a continuously streaming market feed. Check feed status and last-tick time.
- Market data is for this local PAPER workflow only. No live broker order APIs are exposed.

Official Kite references:
- Login and request-token exchange: https://kite.trade/docs/connect/v3/user/
- Instruments dump and quote fields: https://kite.trade/docs/connect/v3/market-quotes/
- WebSocket: https://kite.trade/docs/connect/v3/websocket/
