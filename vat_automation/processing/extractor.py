"""Data extraction from emails - amounts, dates, descriptions."""

import re
from datetime import date
from typing import Optional

from vat_automation.config import AmountPattern, ReferenceData
from vat_automation.models.email_data import EmailData
from vat_automation.processing.matcher import MatchResult
from vat_automation.utils.logger import get_logger


class DataExtractor:
    """Extracts structured data from emails."""

    def __init__(self, ref_data: ReferenceData):
        """Initialize DataExtractor.

        Args:
            ref_data: Reference data with amount patterns.
        """
        self.ref_data = ref_data
        self.logger = get_logger()

    def extract_amount(self, email: EmailData) -> tuple[Optional[str], Optional[str]]:
        """Extract amount from email content.

        Args:
            email: Email data to extract from.

        Returns:
            Tuple of (amount_string, currency) or (None, None).
        """
        content = f"{email.subject} {email.body_text}"

        for pattern_config in self.ref_data.amount_patterns:
            pattern = pattern_config.pattern
            currency = pattern_config.currency

            matches = re.findall(pattern, content, re.IGNORECASE)
            if matches:
                # Take the first match
                match = matches[0]

                # Handle tuple result (from patterns with multiple groups)
                if isinstance(match, tuple):
                    amount_str = match[0]
                    if currency == "detect" and len(match) > 1:
                        currency = match[1]
                else:
                    amount_str = match

                # Clean up the amount string
                amount_str = amount_str.replace(",", "").strip()

                # Validate it's a reasonable number
                try:
                    amount = float(amount_str)
                    if amount > 0:
                        # Format with commas for readability
                        if "." in amount_str:
                            formatted = f"{amount:,.2f}"
                        else:
                            formatted = f"{int(amount):,}"
                        return formatted, currency
                except ValueError:
                    continue

        return None, None

    def extract_date(self, email: EmailData) -> date:
        """Extract date from email.

        Uses the email date header as the primary source.

        Args:
            email: Email data.

        Returns:
            Date of the email.
        """
        return email.date.date()

    def generate_description(
        self, email: EmailData, match_result: MatchResult
    ) -> str:
        """Generate a description for the record.

        Args:
            email: Email data.
            match_result: Match result with provider info.

        Returns:
            Description string.
        """
        subject = email.subject.strip()

        # Clean up common prefixes
        prefixes_to_remove = [
            "Fwd:",
            "FW:",
            "Re:",
            "RE:",
            "[",
        ]
        for prefix in prefixes_to_remove:
            if subject.startswith(prefix):
                subject = subject[len(prefix):].strip()
                # Handle bracket prefix
                if prefix == "[":
                    bracket_end = subject.find("]")
                    if bracket_end != -1:
                        subject = subject[bracket_end + 1:].strip()

        # Truncate if too long
        if len(subject) > 100:
            subject = subject[:97] + "..."

        # Add provider if known and not in subject
        if match_result.provider:
            provider_lower = match_result.provider.lower()
            if provider_lower not in subject.lower():
                subject = f"{match_result.provider} - {subject}"

        return subject

    def extract_provider_name(
        self, email: EmailData, match_result: MatchResult
    ) -> str:
        """Extract or determine provider name.

        Args:
            email: Email data.
            match_result: Match result.

        Returns:
            Provider name string.
        """
        if match_result.provider:
            return match_result.provider

        # Try to derive from sender
        sender_name = email.sender_name.strip()
        if sender_name and len(sender_name) < 50:
            return sender_name

        # Use domain
        domain = email.sender_domain
        if domain:
            # Extract main part of domain
            parts = domain.split(".")
            if len(parts) >= 2:
                return parts[-2].title()
            return domain.title()

        return "Unknown"
