"""Delivery dates."""
from datetime import date, timedelta


def add_business_days(start: date, days: int) -> date:
    """Move forward by a number of working days, skipping Saturday and Sunday."""
    current = start
    while days > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:
            days -= 1
    return current


def is_leap_year(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
