# AI-Trading-Terminal

A safety-first AI-assisted trading platform foundation for NIFTY 50 and BANKNIFTY options, designed for Shoonya and Zerodha with **one active execution broker at a time**.

## Safety defaults

- `TRADING_MODE=PAPER`
- `LIVE_TRADING_ENABLED=false`
- No broker order submission or AI trade decision code exists in Phase 1.
- PostgreSQL is the durable source of truth. Redis is cache/coordination only.
- AI output in future phases is advisory; deterministic risk checks must approve every order proposal.
- Broker switching must be blocked until the active broker's orders and positions are reconciled.

## Stack

- Backend: Python 3.12+, FastAPI, Pydantic Settings, SQLAlchemy Async, Alembic
- Frontend: Next.js App Router, React, TypeScript, Tailwind CSS
- Data: PostgreSQL 16+, Redis 7+
- Tests / quality: Pytest, Ruff, TypeScript

## Local setup

1. Copy `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env.local`.
2. Start infrastructure: `docker compose up -d postgres redis`
3. Backend: `cd backend && python -m venv .venv && source .venv/bin/activate && pip install -e '.[dev]'`
4. Apply migrations: `cd backend && alembic upgrade head`
5. Run API: `cd backend && uvicorn app.main:app --reload --port 8020`
6. Frontend: `cd frontend && npm install && npm run dev`

API docs: `http://localhost:8020/docs`
Frontend: `http://localhost:3000`

## Phase 1 scope

This starter establishes configuration, health/readiness endpoints, async database access, durable application settings, the initial migration, a dashboard shell and CI. Broker authentication, live market feeds, OpenAI decisioning, strategies, risk sizing and execution are intentionally not implemented yet.

## Important

Do not enable live trading by changing environment variables alone. Live trading requires completed broker adapters, order reconciliation, independent risk controls, recovery tests and verification of current broker/exchange requirements. This repository is not investment advice or a guarantee of trading performance.
