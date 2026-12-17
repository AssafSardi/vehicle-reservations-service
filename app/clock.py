from datetime import date, datetime, timezone


def today() -> date:
    return datetime.now(timezone.utc).date()
