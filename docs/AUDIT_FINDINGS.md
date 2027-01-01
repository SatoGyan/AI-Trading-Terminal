# Current repository audit notes

This repository is the local-first AI Trading Terminal for Zerodha Kite. It is separate from earlier trading prototypes and keeps a deliberately narrow execution boundary.

## Current verified scope

- One broker integration: Zerodha Kite.
- One live market-data socket per backend process.
- F&O universe is derived from current CE/PE contracts in the synced NFO master and mapped to NSE equity/index tokens.
- Top 20 fresh F&O gainers and losers are displayed and evaluated by deterministic Open=Low / Open=High rules.
- Qualifying signals select and subscribe an option contract, then wait for a positive, fresh option premium.
- Risk Engine approval is required before a persistent PAPER entry.
- Live broker order placement and reconciliation are not implemented.

## Operational checks still required

- Valid Zerodha API credentials and session.
- Successful current instrument-master sync.
- Correct current NFO/NSE subscriptions and fresh WebSocket ticks.
- Single FastAPI worker.
- Review the dashboard last-scan reason when no signals are generated; a zero signal count alone is not evidence of a code failure.

Do not treat this repository's CI tests as proof of live broker connectivity or trading performance.
