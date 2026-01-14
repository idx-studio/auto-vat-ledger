"""Date utility functions."""

from datetime import date, datetime
from typing import Optional


def parse_year_month(year_month: str) -> tuple[int, int]:
    """Parse YYYY-MM string into year and month.

    Args:
        year_month: String in YYYY-MM format.

    Returns:
        Tuple of (year, month).

    Raises:
        ValueError: If format is invalid.
    """
    parts = year_month.split("-")
    if len(parts) != 2:
        raise ValueError(f"Invalid year-month format: {year_month}")

    year = int(parts[0])
    month = int(parts[1])

    if not (1 <= month <= 12):
        raise ValueError(f"Invalid month: {month}")

    if not (2000 <= year <= 2100):
        raise ValueError(f"Invalid year: {year}")

    return year, month


def get_month_date_range(year_month: str) -> tuple[date, date]:
    """Get the date range for a month.

    Args:
        year_month: String in YYYY-MM format.

    Returns:
        Tuple of (start_date, end_date) where end_date is first day of next month.
    """
    year, month = parse_year_month(year_month)

    start_date = date(year, month, 1)

    if month == 12:
        end_date = date(year + 1, 1, 1)
    else:
        end_date = date(year, month + 1, 1)

    return start_date, end_date


def format_date(d: date, fmt: str = "%Y-%m-%d") -> str:
    """Format a date to string.

    Args:
        d: Date to format.
        fmt: Format string.

    Returns:
        Formatted date string.
    """
    return d.strftime(fmt)
