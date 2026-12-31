# Broker OAuth setup and dashboard connection

## What is implemented

- Protected FastAPI endpoints to start a Shoonya or Zerodha login and complete the callback.
- Next.js server-side proxy routes. The backend admin token stays in server environment variables and is never exposed to browser JavaScript.
- HttpOnly, SameSite=Lax, short-lived browser cookie for the Shoonya OAuth state round-trip.
- A database-backed, hashed, one-time state record consumed by the backend callback.
- Zerodha's documented `redirect_params` field carries `state=<random-value>` back to the registered callback.
- Access tokens are encrypted with Fernet before PostgreSQL persistence.
- Dashboard connection status uses a server-side proxy and never returns access tokens.

No order placement, modification, cancellation, or execution-broker selection is implemented. A separate market-data WebSocket manager is available for Shoonya and Zerodha using an active encrypted broker session.

## 1. Configure backend environment

Set these values in the backend environment (do not commit real values):

- `ADMIN_API_TOKEN`: long random secret used only for trusted server-to-server calls.
- `BROKER_TOKEN_ENCRYPTION_KEY`: a Fernet key; generate once with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Keep a protected backup and reuse the same key across restarts.
- `SHOONYA_CLIENT_ID`, `SHOONYA_USER_ID`, `SHOONYA_SECRET_CODE`.
- `ZERODHA_API_KEY`, `ZERODHA_API_SECRET`.

Keep `TRADING_MODE=PAPER` and `LIVE_TRADING_ENABLED=false`.

## 2. Configure frontend server environment

Before opening broker connection controls, configure the private dashboard gate:

- `DASHBOARD_ACCESS_PASSWORD`: a strong, unique password for the single-user dashboard.
- `APP_SESSION_SECRET`: a random secret with at least 32 characters. Keep it independent from broker credentials and the backend admin token.

The login endpoint verifies the password server-side and issues an 8-hour HttpOnly, Secure-in-production, SameSite=Lax signed session cookie. Broker login and broker-status proxy routes require that session. Apply reverse-proxy or hosting-provider rate limits to `/api/auth/login`; do not expose the dashboard as an unauthenticated public service.


Set these in the Next.js server environment:

- `BACKEND_API_URL`: backend API base URL ending in `/api`, for example `https://api.example.com/api`.
- `BACKEND_ADMIN_TOKEN`: exactly the same secret as backend `ADMIN_API_TOKEN`.

Do not prefix either with `NEXT_PUBLIC_`. These are server-only secrets.

## 3. Register exact callback URLs with brokers

The registered redirect URL for both providers must point to the Next.js host:

- Shoonya: `https://<your-frontend-host>/api/brokers/shoonya/callback`
- Zerodha: `https://<your-frontend-host>/api/brokers/zerodha/callback`

Use the exact HTTPS URL, including path and case. In local development, configure the corresponding local callback URL only if the broker portal supports it. A public HTTPS test host is usually easier.

### Shoonya prerequisite

Shoonya requires the API Client ID's static public IP to be whitelisted before OAuth token exchange can succeed. Whitelist the static egress IP of the backend server, not the developer laptop IP, when the backend performs the token exchange. The manual OAuth flow documents the authorize URL with `client_id`, then redirects to the registered URL with a one-time `code`; it does not document a `state` query parameter. This implementation therefore keeps state in a short-lived HttpOnly cookie on the frontend host and validates its digest in PostgreSQL.

### Zerodha prerequisite

Register the exact redirect URL in the Kite Connect developer console. The login URL uses `v=3` and `api_key`; `redirect_params` carries a URL-encoded `state=<value>` string to the redirect URL. The backend validates that callback state matches the short-lived HttpOnly cookie and the one-time database record.

## 4. Database migration

Run:

```bash
cd backend
alembic upgrade head
```

Migration `0002_broker_sessions` creates the broker session and OAuth state tables. Session tokens are encrypted before insert; the raw token is not returned by the API.

## 5. Connect from dashboard

1. Start PostgreSQL and Redis.
2. Start the backend and frontend with the environment values above.
3. Open the dashboard's Broker Accounts panel.
4. Select Connect Broker for a configured provider.
5. Complete login on the broker-hosted page.
6. The callback is forwarded from Next.js to FastAPI; the one-time state is consumed and the token exchange is performed server-side.
7. Refresh dashboard status. A successful token exchange and account identity match will show an active session with an expiry time.

If login fails, verify the exact callback URL, backend static egress IP registration (Shoonya), API access enablement, credential values and the server environment. Never paste passwords, OTPs, API secrets or access tokens into chat or issue trackers.

## 6. Start a live market-data feed (optional)

After a successful broker OAuth login, open the dashboard's Market Overview panel. Choose the provider and enter current instrument identifiers from that broker's instrument master.

Shoonya input uses comma-separated `EXCHANGE|TOKEN` values, for example `NSE|<token>,NFO|<token>`.

Kite input uses `instrument_token:SYMBOL` on each line. The Kite WebSocket supports up to 3,000 instruments per connection; this application subscribes in full mode and decodes supported quote/index packets.

The controls call server-side proxy endpoints. The admin token and broker access token never enter browser JavaScript. Only one market-data socket is active in this application process; switching provider stops the prior feed. Reconnect loops re-authenticate and re-subscribe. A stale feed (no tick for more than 15 seconds) is marked STALE. REST status reflects last tick receipt, not merely a stored OAuth session.

Current feed endpoints:
- `POST /api/market/connect/shoonya` with JSON `{"subscriptions":["NSE|<token>"]}`
- `POST /api/market/connect/zerodha` with JSON `{"token_symbols":{"<integer-token>":"NIFTY 50"}}`
- `POST /api/market/disconnect`
- `GET /api/market/status` and `GET /api/market/snapshot`

Only connect/disconnect endpoints require `X-Admin-Token`. Use the dashboard controls rather than manually adding credentials to a browser request. The feed adapters and packet parsers are unit-tested; an actual broker connection still requires your valid API session, permitted segment, network access and correct instrument IDs.

## 7. Security and current limitations

- The broker status and login/callback endpoints require `X-Admin-Token`.
- The frontend proxy holds the admin token only in server environment variables.
- OAuth state is hashed in PostgreSQL, expires after ten minutes, and is consumed once.
- Shoonya's manual OAuth flow has no documented state parameter; the frontend callback cookie is required.
- Zerodha state must match both the returned `redirect_params` state and the HttpOnly cookie.
- Callback errors do not echo the broker token or raw callback code.
- There is no logout/revoke endpoint yet.
- A stored token is proof of successful token exchange, not proof of a continuously streaming market feed. Check Market Overview connection state and last-tick time.
- Actual exchange data is available only after manually starting the relevant feed with correct current instrument tokens; the local simulator is synthetic.
- No live orders are possible from this release. The app remains PAPER-only.

## Official provider references

- Shoonya manual OAuth: https://www.shoonya.com/api-documentation/manual-authentication-oauth
- Shoonya authentication overview: https://shoonya.com/api-documentation/auth-overview
- Shoonya IP whitelisting: https://www.shoonya.com/api-documentation/ip-whitelisting
- Kite Connect login and request-token exchange: https://kite.trade/docs/connect/v3/user/
