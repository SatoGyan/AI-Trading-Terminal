# Zerodha authentication integration

## Scope and safety

The current broker integration supports Zerodha Kite only. It implements login URL construction, request-token checksum generation, token exchange, token-expiry calculation, OAuth-state validation and encrypted session storage. It does not implement place/modify/cancel orders, broker-side execution, reconciliation or failover. Live trading remains disabled.

## Zerodha Kite Connect

- Login URL uses the Kite v3 API key.
- The redirect_params value carries a one-time random state through the callback.
- Callback provides a one-time request_token; the backend exchanges it at the Kite session-token endpoint.
- Checksum is SHA-256 of api_key + request_token + api_secret.
- Access tokens expire at 6:00 AM the following day in Asia/Kolkata. A new interactive login is required for the next session.
- API secrets and access tokens remain server-side.

## Session security

- Treat access tokens as passwords. Never log them or return them to the browser.
- Before persistence, encrypt tokens with BROKER_TOKEN_ENCRYPTION_KEY using Fernet.
- Generate the key once, keep it outside Git and back it up securely. Losing the key makes previously encrypted sessions unusable.
- Use TLS for browser callbacks and API communication.
- OAuth state is hashed in PostgreSQL, expires after ten minutes and is consumed once.

## Market-data terms and storage

The Kite instrument dump is refreshed by the user from the authenticated broker endpoint. Provider provenance is attached to every normalized tick. Before storing, replaying, paper-trading or redistributing any market data, verify the current Kite account agreement and written permission for the intended use. The local application currently holds ticks in memory for the live feed and stores PAPER trade/signal records.

## Before enabling any future live trading

- Confirm API access and enabled exchanges/segments with Zerodha.
- Confirm current retail-algo and broker requirements.
- Test session expiry, reconnect, ambiguous network failures and reconciliation with mock responses.
- Keep live order writes disabled until broker-specific compliance and permission are verified.

## Official references

- Kite Connect login and request-token exchange: https://kite.trade/docs/connect/v3/user/
- Kite Connect instruments and market quotes: https://kite.trade/docs/connect/v3/market-quotes/
- Kite Connect WebSocket: https://kite.trade/docs/connect/v3/websocket/
