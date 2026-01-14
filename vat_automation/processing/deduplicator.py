"""Deduplication logic for emails across accounts."""

from typing import Optional

from vat_automation.models.email_data import EmailData
from vat_automation.utils.logger import get_logger


class Deduplicator:
    """Tracks and filters duplicate emails across accounts.

    Uses a hash of subject + date + sender to identify duplicates.
    """

    def __init__(self):
        """Initialize Deduplicator."""
        self.seen_hashes: dict[str, str] = {}  # hash -> account_name
        self.logger = get_logger()

    def is_duplicate(self, email: EmailData) -> bool:
        """Check if email is a duplicate.

        Args:
            email: Email to check.

        Returns:
            True if this email has been seen before.
        """
        hash_key = email.get_dedup_hash()
        return hash_key in self.seen_hashes

    def get_original_account(self, email: EmailData) -> Optional[str]:
        """Get the account where this email was first seen.

        Args:
            email: Email to check.

        Returns:
            Account name where first seen, or None if not a duplicate.
        """
        hash_key = email.get_dedup_hash()
        return self.seen_hashes.get(hash_key)

    def mark_seen(self, email: EmailData) -> None:
        """Mark an email as seen.

        Args:
            email: Email to mark.
        """
        hash_key = email.get_dedup_hash()
        self.seen_hashes[hash_key] = email.account_name

    def process(self, email: EmailData) -> bool:
        """Process an email - check for duplicate and mark if new.

        Args:
            email: Email to process.

        Returns:
            True if email should be processed (not a duplicate).
        """
        if self.is_duplicate(email):
            original_account = self.get_original_account(email)
            self.logger.debug(
                f"Skipping duplicate: '{email.subject[:40]}...' "
                f"(first seen in {original_account})"
            )
            return False

        self.mark_seen(email)
        return True

    def filter_duplicates(self, emails: list[EmailData]) -> list[EmailData]:
        """Filter out duplicate emails from a list.

        Args:
            emails: List of emails to filter.

        Returns:
            List of unique emails.
        """
        unique = []
        duplicates = 0

        for email in emails:
            if self.process(email):
                unique.append(email)
            else:
                duplicates += 1

        if duplicates > 0:
            self.logger.info(f"Filtered out {duplicates} duplicate emails")

        return unique

    def reset(self) -> None:
        """Reset the deduplicator state."""
        self.seen_hashes.clear()

    @property
    def seen_count(self) -> int:
        """Get count of unique emails seen."""
        return len(self.seen_hashes)
