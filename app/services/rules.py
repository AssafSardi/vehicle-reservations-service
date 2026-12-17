from datetime import date

from ..exceptions import InvalidDateRange


def check_range(start: date, end: date) -> None:
    if end <= start:
        raise InvalidDateRange()
