# Backend

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e "[dev]"
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload --port 8020
```

## Useful commands

```bash
pytest -q
ruff check app tests
ruff format --check app tests
alembic current
```

The API starts in PAPER mode; no broker order endpoints are included in this phase.
