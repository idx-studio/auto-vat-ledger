"""Purchase record data model."""

from dataclasses import dataclass, field
from datetime import date
from typing import Optional


@dataclass
class Record:
    """A VAT purchase evidence record.

    Attributes:
        id: Unique identifier in format YYYY-MM-0001.
        date: Date of the purchase/invoice.
        provider: Vendor/provider name.
        cost_type: Category of the expense.
        description: Description of the purchase.
        total_amount: Amount (best-effort parsed, may be empty).
        currency: Currency code (KRW, USD, EUR, etc.).
        attachment_path: Path to downloaded attachment file.
        needs_review: Whether this record needs manual review.
        review_reason: Reason for manual review (if applicable).
        email_id: Gmail message ID for reference.
        account_name: Which Gmail account this came from.
        is_placeholder: Whether this is a placeholder for manual entry.
    """

    id: str
    date: Optional[date]
    provider: str
    cost_type: str
    description: str
    total_amount: Optional[str] = None
    currency: Optional[str] = None
    attachment_path: Optional[str] = None
    needs_review: bool = False
    review_reason: Optional[str] = None
    email_id: Optional[str] = None
    account_name: Optional[str] = None
    is_placeholder: bool = False

    def to_markdown_row(self) -> str:
        """Convert record to a Markdown table row.

        Returns:
            Markdown formatted table row string.
        """
        amount_str = self.total_amount or ""
        if self.currency and amount_str:
            amount_str = f"{amount_str} {self.currency}"

        # Handle placeholder records
        if self.is_placeholder:
            date_str = "-"
            description = "📝 MANUAL ENTRY REQUIRED"
            amount_str = "-"
        else:
            date_str = self.date.isoformat() if self.date else "-"
            description = self.description
            if self.needs_review:
                description += " ⚠️"

        return (
            f"| {self.id} | {date_str} | {self.provider} | "
            f"{self.cost_type} | {description} | {amount_str} |"
        )

    @staticmethod
    def markdown_header() -> str:
        """Get the Markdown table header.

        Returns:
            Markdown formatted table header string.
        """
        return (
            "| ID | Date | Provider | Cost Type | Description | Amount |\n"
            "|-----|------|----------|-----------|-------------|--------|"
        )


def generate_record_id(year_month: str, sequence: int) -> str:
    """Generate a record ID in format YYYY-MM-0001.

    Args:
        year_month: Year and month in YYYY-MM format.
        sequence: Sequence number (1-based).

    Returns:
        Formatted record ID string.
    """
    return f"{year_month}-{sequence:04d}"
