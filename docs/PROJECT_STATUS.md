# Implementation status and boundaries

This page distinguishes code that is present in the repository from operations that require account credentials or additional implementation work.

## Implemented in this branch

| Area | Status |
|---|---|
| Private dashboard login | Implemented; server-side password verification and HttpOnly signed session |
| Shoonya OAuth | Implemented; encrypted broker session persistence |
| Zerodha OAuth | Implemented; encrypted broker session persistence |
| Local demo feed | Implemented; synthetic index and option-premium ticks clearly marked DEMO |
| Shoonya WebSocket adapter | Implemented; JSON connect/ack, subscriptions, tk/tf tick merge, reconnect |
| Zerodha Kite WebSocket adapter | Implemented; subscribe/full mode, supported binary packet parsing, reconnect |
| Common feed lifecycle | Implemented; single selected feed per backend process, status and stale detection |
| Instrument master | Implemented; Shoonya NSE/NFO ZIP and Kite authenticated CSV parsing, upsert and search |
| Open=Low / Open=High evaluator | Implemented as a deterministic module; not a market-wide auto scanner |
| Risk Engine | Implemented; whole-lot sizing and hard caps independent from AI |
| PAPER OMS | Implemented; PostgreSQL journal, capital reservation, manual entry/close, P&L and tick-based premium exits |
| OpenAI advisory | Implemented as opt-in structured advisory; cannot change signal, sizing, limits or orders |
| Dashboard | Implemented; broker connections, market feed, instruments, PAPER journal and AI advisory |
| CI and local setup | GitHub Actions and Windows PowerShell setup guide included |

## Requires user-supplied local configuration

- Shoonya / Zerodha API credentials and broker permissions.
- A Shoonya server public egress IP allowlisted by the broker, where required.
- Private dashboard password, session secret, backend admin token and Fernet key.
- Optional OpenAI API key and model name.
- A successful OAuth login and current instrument master sync.
- Correct option token subscriptions for the chosen feed.

Never commit environment files and never share passwords, OTPs, API secrets or access tokens in chat.

## Not implemented / not claimed complete

- Live order placement, modification, cancellation, reconciliation or execution-broker selection.
- Fully automated market-wide F&O scanner and a 09:15 IST scheduled strategy engine.
- Automatic option contract selection and feed subscription orchestration for every candidate.
- Automatic Open=Low/Open=High signal-to-paper-entry workflow. The evaluator exists and the PAPER OMS can be tested independently, but automatic entry is not wired.
- Multi-worker/distributed market feed lease, Redis-backed fan-out, tick/candle persistence, replay or backtesting.
- Automated risk/AI capital-allocation orchestration across strategies.
- Broker-side order/position reconciliation or proof of a connected live account.

## Important execution safety

This branch is PAPER-only. Settings validation rejects `TRADING_MODE=LIVE` and rejects `LIVE_TRADING_ENABLED=true`. `DEFAULT_EXECUTION_BROKER` remains `NONE`. No broker order endpoint or order-placement adapter is present.

A successful OAuth callback only confirms token exchange and encrypted persistence. A WebSocket's CONNECTED state means the transport handshake succeeded; STREAMING requires ticks to arrive. A feed can become STALE after 15 seconds without a tick. Neither a stored OAuth session nor a simulated feed proves actual account market-data permissions.

A PAPER stop/target exit is processed on the next matching option tick. A disconnected feed cannot guarantee a stop exit. Use the PAPER system for software testing only, not for real-money risk protection.
