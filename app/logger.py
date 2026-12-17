"""Logs carry ids and error codes only: never customer ids, request bodies,
idempotency keys or database error text (which can quote row values)."""

import logging

log = logging.getLogger("rental")
if not log.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
