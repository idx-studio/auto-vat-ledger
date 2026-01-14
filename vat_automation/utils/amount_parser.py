"""Amount parsing utilities."""

import re
from typing import Optional


def parse_amount(text: str) -> Optional[float]:
    """Parse a numeric amount from text.

    Args:
        text: Text containing an amount.

    Returns:
        Parsed float amount or None.
    """
    # Remove currency symbols and whitespace
    cleaned = re.sub(r"[₩$€원\s]", "", text)

    # Remove commas
    cleaned = cleaned.replace(",", "")

    try:
        return float(cleaned)
    except ValueError:
        return None


def format_amount(amount: float, currency: str = "KRW") -> str:
    """Format an amount with proper formatting.

    Args:
        amount: Numeric amount.
        currency: Currency code.

    Returns:
        Formatted amount string.
    """
    if currency == "KRW":
        # Korean Won typically doesn't have decimals
        return f"{int(amount):,}"
    else:
        # Other currencies use 2 decimal places
        return f"{amount:,.2f}"
