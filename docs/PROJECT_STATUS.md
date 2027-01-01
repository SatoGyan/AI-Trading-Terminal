# Implementation status and boundaries

This page distinguishes code in the repository from operations that still require local broker credentials, data permissions or future development.

## Implemented

| Area | Status |
|---|---|
| Private dashboard login | Server-side password verification and HttpOnly signed session |
| Broker integration | Zerodha Kite OAuth and encrypted session persistence |
| Market data | Kite WebSocket, reconnects, stale status and dynamic option-token subscriptions |
| Instrument master | Authenticated Kite CSV import, PostgreSQL upsert/search and NFO contract picker |
| F&O universe | Derives current CE/PE underlyings and maps them to NSE cash/index tokens |
| Top movers | Ranks up to 20 fresh F&O gainers and 20 fresh F&O losers on each scan cycle |
| Strategy | Open=Low -> BUY_CE; Open=High -> BUY_PE; deterministic evaluator |
| IST scheduler | Persistent Start/Pause state; weekday 09:15–15:30 IST window |
| Automatic option selection | Nearest-expiry, nearest-strike CE/PE from synced NFO master |
| Automatic feed subscription | Scanner subscribes selected option token on active Kite socket |
| Persistent signal journal | Unique strategy/source/underlying/India-session-date key |
| Signal-to-PAPER workflow | Waits for fresh positive option premium tick, then uses Risk Engine and PAPER OMS |
| PAPER risk exits | Premium-relative stop/target, contract tick-size rounding, lot sizing, capital reservation, daily loss and trade caps |
| Dashboard | F&O universe size, fresh quote count, last scan reason, top movers and recent signal journal |
| Safety | PAPER enforced, LIVE disabled, DEFAULT_EXECUTION_BROKER=NONE; no broker order API |

## Local configuration still required

- Zerodha Kite API key/secret, account permissions and a successful OAuth session.
- Private dashboard password, session secret, backend admin token and Fernet key.
- Optional OpenAI API key and model name.
- Sync the current Kite instrument master and connect the F&O feed before starting PAPER Automation.
- Click Start PAPER Automation. It is disabled by default and its enabled state persists in PostgreSQL.

Never commit environment files or share passwords, OTPs, API secrets or access tokens in chat.

## Remaining implementation boundaries

- The F&O universe is derived from current NFO CE/PE rows with a matching NSE equity/index instrument. Unmatched symbols are listed by the feed-defaults API.
- Daily instrument-master sync is manual; automated daily download is not implemented.
- The session window uses weekday/IST checks but does not yet include the official NSE holiday calendar.
- Market tick/candle history persistence, replay and historical backtesting are not implemented.
- Multi-worker/distributed scanner lease and Redis fan-out are not implemented. Run one FastAPI worker.
- Broker-side order/position reconciliation and live order placement, modification or cancellation are not implemented.

## Important execution safety

Automation can create PAPER entries without another click after it has been explicitly armed. It never submits a broker order. The scanner does not manufacture signals: no signal is a valid outcome when none of the ranked movers satisfies the strict Open=Low or Open=High condition. The selected option is subscribed automatically and a fresh matching premium tick is required before Risk Engine evaluation.

A stale or disconnected feed blocks new entries. A PAPER stop/target exit is processed on the next matching option tick; a disconnected feed cannot guarantee a stop exit. Historical PAPER trade records are retained when the legacy broker is removed.
