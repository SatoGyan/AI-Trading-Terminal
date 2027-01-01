# Architecture

The current release is a local-first modular monolith with a single Zerodha Kite market-data adapter.

## Market-data and strategy flow

1. The authenticated Kite instruments dump is normalized and upserted into PostgreSQL.
2. The F&O NFO contracts define the current underlying universe.
3. Matching NSE equity/index instruments are subscribed over one Kite WebSocket.
4. The market-data engine normalizes fresh quote ticks and marks the feed stale after 15 seconds without a new tick.
5. The strategy scheduler ranks fresh F&O quotes and evaluates deterministic Open=Low / Open=High rules on the top 20 gainers and top 20 losers.
6. A qualifying signal selects an option contract from the synced NFO master and dynamically subscribes that option token.
7. A fresh option premium tick is required before the deterministic Risk Engine can approve a PAPER entry.
8. The PAPER OMS stores the position, premium stop/target, quantity, capital reservation and P&L in PostgreSQL.

## Trading safety boundary

The strategy and OpenAI advisory cannot call broker order APIs. The current configuration enforces TRADING_MODE=PAPER, LIVE_TRADING_ENABLED=false and DEFAULT_EXECUTION_BROKER=NONE. There are no live order placement, modification, cancellation or reconciliation endpoints.

## Persistence and process model

PostgreSQL stores broker sessions, instrument masters, automation settings, signal journal and PAPER trades. Redis is present for local infrastructure and future coordination, but the scanner is currently a single-process background task. Run one FastAPI worker; multi-worker leases and feed fan-out are not implemented.
