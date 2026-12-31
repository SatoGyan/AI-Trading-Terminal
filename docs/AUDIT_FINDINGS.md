# Existing GL-Strategy audit notes

The existing `SatoGyan/GL-Strategy` repository was inspected as a reference. Its top-level layout includes backend, frontend, docs and CI. It has an established FastAPI/SQLAlchemy/Alembic foundation, Shoonya-oriented documentation and tests, a Next.js frontend and PAPER-first documentation.

The new terminal is intentionally independent. Reuse should be selective and based on file-level review and tests. Do not assume existing tests prove current live broker connectivity. Zerodha integration, a unified dual-broker contract, AI orchestration, dynamic capital allocation, and single-active-execution-broker enforcement require fresh implementation and tests.
