# Architecture – Phase 1

The initial deployment is a modular monolith with clearly separated packages. Background workers and broker adapters will be introduced in later phases.

## Trading safety boundary

Future flow: broker market data -> normalized market events -> deterministic indicators/strategies -> AI analysis proposal -> schema validation -> deterministic risk engine -> single-active-broker OMS -> broker adapter. The AI service must not possess broker order credentials or invoke order submission directly.

## Single active execution broker

A database-backed execution lease with expiry, fencing token and heartbeat will be required before live execution. Broker switching is prohibited while the old broker has unresolved orders, non-zero positions or incomplete reconciliation. One broker is selected for order execution at a time; market-data subscriptions can be independent.

## Persistence

PostgreSQL stores durable settings, events, orders, fills, positions and audit history. Redis is limited to ephemeral coordination/cache/pub-sub. Critical state must survive Redis loss and process restarts.
