# Implementation plan and status

## Completed in the current PAPER-first release

1. Foundation: FastAPI, Next.js, PostgreSQL, Alembic, Redis infrastructure, health and settings.
2. Zerodha Kite authentication: OAuth state, encrypted access-token persistence and server-only callbacks.
3. Market engine: Kite WebSocket, normalized quotes, reconnect handling, stale-feed detection and dynamic option subscriptions.
4. Instrument master: authenticated Kite CSV sync, NFO options, NSE cash/index mapping and contract picker.
5. Strategy automation: persistent IST scheduler, Top 20 F&O gainers/losers, Open=Low / Open=High rules, automatic option selection and signal journal.
6. PAPER OMS and risk: capital limits, whole-lot sizing, premium stop/target, tick-driven exits and durable trade history.
7. Dashboard: Zerodha-only connection, F&O feed coverage, scan reasons, top movers, signal journal and Start/Pause controls.
8. Optional AI advisory: structured review only; it cannot change the deterministic signal or risk decision.

## Remaining phases

- Automated daily Kite instrument-master sync and NSE holiday-calendar integration.
- Persistent market tick/candle history, replay and historical backtesting.
- Multi-worker/distributed scanner lease and Redis market-data fan-out.
- Broker-side order/position reconciliation.
- Any future live order capability only after regulatory, exchange and broker requirements are independently verified and the product has an explicit safety review.

The current app is PAPER-only and does not submit broker orders.
