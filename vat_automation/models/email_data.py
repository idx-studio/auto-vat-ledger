"""Email data model for parsed Gmail messages."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Attachment:
    """Email attachment metadata.

    Attributes:
        attachment_id: Gmail attachment ID.
        filename: Original filename.
        mime_type: MIME type of the attachment.
        size: Size in bytes.
    """

    attachment_id: str
    filename: str
    mime_type: str
    size: int = 0


@dataclass
class EmailData:
    """Parsed email data from Gmail.

    Attributes:
        message_id: Gmail message ID.
        thread_id: Gmail thread ID.
        sender: Sender email address.
        sender_name: Sender display name.
        subject: Email subject line.
        date: Email date/time.
        body_text: Plain text body content.
        body_html: HTML body content.
        attachments: List of attachments.
        labels: Gmail labels.
        account_name: Which Gmail account this came from.
    """

    message_id: str
    thread_id: str
    sender: str
    sender_name: str
    subject: str
    date: datetime
    body_text: str = ""
    body_html: str = ""
    attachments: list[Attachment] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    account_name: str = ""

    @property
    def sender_domain(self) -> str:
        """Extract domain from sender email address.

        Returns:
            Domain part of the email address.
        """
        if "@" in self.sender:
            return self.sender.split("@")[1].lower()
        return ""

    @property
    def has_attachments(self) -> bool:
        """Check if email has any attachments.

        Returns:
            True if there are attachments.
        """
        return len(self.attachments) > 0

    @property
    def pdf_attachments(self) -> list[Attachment]:
        """Get only PDF attachments.

        Returns:
            List of PDF attachments.
        """
        return [
            att for att in self.attachments
            if att.mime_type == "application/pdf" or att.filename.lower().endswith(".pdf")
        ]

    def get_dedup_hash(self) -> str:
        """Generate a hash for deduplication.

        Uses subject + date + sender to create a unique identifier
        for detecting duplicate emails across accounts.

        Returns:
            Hash string for deduplication.
        """
        import hashlib

        # Normalize the date to just the date part (ignore time)
        date_str = self.date.strftime("%Y-%m-%d")

        # Create a consistent string for hashing
        content = f"{self.subject.strip().lower()}|{date_str}|{self.sender.lower()}"

        return hashlib.md5(content.encode()).hexdigest()
