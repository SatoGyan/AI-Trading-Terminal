# Implementation plan

1. Foundation: configuration, DB, Redis, health/readiness, settings, CI.
2. Broker adapters: Shoonya and Zerodha authentication, sessions, instrument mapping and read-only account checks.
3. Market engine: WebSocket feeds, timestamp normalization, candle builder and stale-data detection.
4. Strategy engine: deterministic strategy candidates and historical replay.
5. AI: OpenAI structured analysis, prompt versioning, timeout/cost controls and decision audit.
6. Risk/OMS: sizing, exposure limits, single broker lease, idempotent orders, state machine and reconciliation.
7. Paper forward test and recovery validation.
8. Live readiness only after broker/exchange compliance verification and explicit operator enablement.
