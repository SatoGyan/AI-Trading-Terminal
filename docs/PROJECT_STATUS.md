# Implementation status and boundaries

This page distinguishes code that is present in the repository from operations that require account credentials or additional implementation work.

## Implemented

| Area | Status |
|---|---|
| Private dashboard login | Server-side password verification and HttpOnly signed session |
| Shoonya OAuth | Encrypted broker session persistence |
| Zerodha OAuth | Encrypted broker session persistence |
| Broker market data | Shoonya and Kite WebSocket adapters, reconnects, stale status and dynamic option-token subscriptions |
| Instrument master | Shoonya NSE/NFO ZIP and Kite authenticated CSV parsing, PostgreSQL upsert/search and contract picker |
| Open=Low / Open=High strategy | Deterministic CE/PE evaluator using India session dates |
| IST automation scheduler | Persistent start/pause state; weekday 09:15–15:30 IST scan window |
| Automated option selection | Nearest-expiry, nearest-strike CE/PE selection from the synced NFO master for NIFTY and BANKNIFTY |
| Automatic feed subscription | Scanner adds the selected option token to the already-active Shoonya/Kite WebSocket |
| Persistent signal journal | Unique daily strategy/source/underlying key prevents repeat signals after restarts |
| Signal-to-PAPER workflow | Waits for a fresh positive option premium tick, then submits the entry to the deterministic Risk Engine and PAPER OMS |
| PAPER risk exits | Premium-relative stop/target, lot sizing, capital reservation, max daily loss, daily trade cap and tick-driven exits |
| Dashboard | Broker status, market feed, PAPER OMS, AI advisory, automation start/pause, scanner status and signal journal |
| Safety | PAPER mode enforced, LIVE disabled, DEFAULT_EXECUTION_BROKER=NONE; no broker order API |

## Local configuration still required

- Shoonya / Zerodha API credentials and broker permissions.
- A Shoonya server public egress IP allowlisted by the broker, where required.
- Private dashboard password, session secret, backend admin token and Fernet key.
- Optional OpenAI API key and model name.
- Successful OAuth, daily instrument-master sync and correct live market-data permissions.
- Click Start PAPER Automation on the dashboard. It is disabled by default and its enabled state persists in PostgreSQL.

Never commit environment files and never share passwords, OTPs, API secrets or access tokens in chat.

## Remaining implementation boundaries

- The automated strategy currently scans the NIFTY 50 and BANKNIFTY index feeds, not every stock in the F&O universe or a top-gainers/top-losers basket.
- Automatic daily instrument-master download/scheduling is not included; sync the broker master before each session.
- Market tick/candle history persistence, replay and historical backtesting are not implemented.
- Multi-worker/distributed scanner lease and Redis fan-out are not implemented. Run a single FastAPI worker for this release.
- NSE holiday-calendar integration is not included. The scheduler uses weekday/time checks and additionally requires fresh live broker ticks.
- Broker-side order/position reconciliation and live order placement, modification or cancellation are not implemented.

## Important execution safety

Automation can create PAPER entries without an extra click after it has been explicitly armed. It never submits a broker order. A signal is saved once per broker, underlying and India session date. The selected option is subscribed automatically and the scanner waits for a fresh matching premium tick before requesting a PAPER entry. The configured premium stop and target are percentages of the option entry premium; the strategy's underlying stop/target levels are separately journaled and are not treated as option prices.

A stale or disconnected feed blocks new automated entries. A PAPER stop/target exit is processed on the next matching option tick; a disconnected feed cannot guarantee a stop exit. Do not treat the PAPER system as real-money risk protection.
