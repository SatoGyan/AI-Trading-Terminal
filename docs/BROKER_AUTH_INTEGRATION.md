# Broker authentication integration – Phase 2

## Scope and safety

This phase adds provider-specific login URL construction, authorization-code checksum generation, token exchange, token-expiry calculation, OAuth-state helpers, and encrypted-token utilities. It does **not** add place/modify/cancel order methods, automated execution, or a broker failover path. Live trading remains disabled.

## Shoonya

- Interactive OAuth authorize URL: `https://api.shoonya.com/OAuthlogin/authorize/oauth?client_id=<client_id>`.
- Generate a unique, unguessable state for each login. Pass it as the optional `state` parameter when the account/app flow supports it; persist the expected value server-side with a short TTL and consume it once on callback.
- Callback provides a short-lived, one-time `code`; exchange it at `https://api.shoonya.com/NorenWClientAPI/GenAcsTok`.
- Checksum: SHA-256 of `client_id + secret_code + auth_code`.
- Access token validity is 24 hours from generation. There is no refresh-token flow; re-authentication must be an explicit user action.
- The configured Client ID's static IP must be whitelisted before the OAuth flow and API calls can work.

## Zerodha Kite Connect

- Login URL: `https://kite.zerodha.com/connect/login?v=3&api_key=<api_key>`.
- An optional `redirect_params` value carries the login state through the redirect; verify it against the server-side expected state before processing the callback.
- Callback provides a one-time `request_token`; exchange it at `https://api.kite.trade/session/token`.
- Checksum: SHA-256 of `api_key + request_token + api_secret`.
- Access tokens expire at 6:00 AM on the following day (Asia/Kolkata); a new interactive login is required for the next session.
- API secrets and access tokens must remain server-side.

## Session security

- Treat access tokens as passwords. Never log them or return them to the browser.
- Before persistence, encrypt tokens with `BROKER_TOKEN_ENCRYPTION_KEY` using Fernet.
- Generate the key once, keep it outside Git, and back it up securely. Losing the key makes previously encrypted sessions unusable.
- Rotate broker sessions by obtaining a new token; revoke/delete superseded encrypted sessions according to retention policy.
- Use TLS for all browser callbacks and API communication.
- The current state helper only generates and constant-time compares values. A later callback service must store the expected state in PostgreSQL/Redis with a short TTL, bind it to the initiating user/session, and atomically consume it once. Comparing a value supplied by the same callback without server-side storage is not CSRF protection.

## Market-data terms and storage

Broker data is not automatically interchangeable. Before storing, replaying, paper-trading, or redistributing any provider's feed, verify the current account agreement and written broker permission. In particular, do not persist Zerodha/Kite market data or use it as a live-data paper-trading source unless the current Kite terms explicitly permit that use for the account. Keep provider provenance attached to every market-data event and make provider-specific storage policies configurable.

## Single active execution broker

The platform may maintain sessions with both brokers, but execution authorization must select exactly one broker account at a time. No automatic failover is permitted. A broker switch must be blocked until open orders, pending triggers, and positions on the previous broker have been reconciled and proven flat. This gate must be implemented with the OMS and reconciliation modules before any live order-write capability exists.

## Before enabling live trading

- Confirm API access and enabled exchanges/segments with each broker.
- Confirm static egress IP registration and applicable retail-algo requirements.
- Confirm allowed order types, rate limits, algo tagging/ID rules and session lifecycle.
- Test session expiry, reconnect, ambiguous network failures, and order reconciliation with mock responses first.
- Keep live order writes disabled until broker-specific compliance and exchange/broker permissions are verified.

## Official references

- Shoonya manual OAuth: https://www.shoonya.com/api-documentation/manual-authentication-oauth
- Shoonya authentication overview: https://www.shoonya.com/api-documentation/auth-overview
- Shoonya IP whitelisting: https://www.shoonya.com/api-documentation/ip-whitelisting
- Shoonya vendor OAuth state: https://www.shoonya.com/api-documentation/vendors-partners
- Kite Connect login flow: https://kite.trade/docs/connect/v3/user/
- Kite Connect WebSocket: https://kite.trade/docs/connect/v3/websocket/
