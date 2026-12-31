# Security principles

- Keep secrets only in environment/secret manager; never commit `.env`.
- Redact API keys, tokens and passwords from logs.
- Encrypt broker session tokens at rest before broker authentication is implemented.
- Enforce least privilege and separate market-data access from order execution.
- Require explicit live-trading activation and independent risk approval.
- Use idempotency keys, broker order reconciliation and a kill switch before live orders.
- Treat all AI output and market text as untrusted input.
