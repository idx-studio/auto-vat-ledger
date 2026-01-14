"""Attachment download handler."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from vat_automation.gmail.client import GmailClient
from vat_automation.models.email_data import Attachment, EmailData
from vat_automation.utils.logger import get_logger


@dataclass
class DownloadResult:
    """Result of an attachment download.

    Attributes:
        success: Whether download succeeded.
        filepath: Path to downloaded file (if successful).
        error: Error message (if failed).
        attachment: Original attachment info.
    """

    success: bool
    filepath: Optional[Path] = None
    error: Optional[str] = None
    attachment: Optional[Attachment] = None


class AttachmentDownloader:
    """Downloads attachments from Gmail messages."""

    def __init__(self, gmail_client: GmailClient, allowed_types: list[str] | None = None):
        """Initialize AttachmentDownloader.

        Args:
            gmail_client: Gmail client for API access.
            allowed_types: List of allowed file extensions (e.g., ['.pdf', '.png']).
        """
        self.gmail_client = gmail_client
        self.allowed_types = allowed_types or [".pdf", ".png", ".jpg", ".jpeg"]
        self.logger = get_logger()

    def _is_allowed_type(self, filename: str) -> bool:
        """Check if file type is allowed.

        Args:
            filename: Filename to check.

        Returns:
            True if file type is allowed.
        """
        ext = Path(filename).suffix.lower()
        return ext in self.allowed_types

    def _sanitize_filename(self, filename: str) -> str:
        """Sanitize filename for filesystem.

        Args:
            filename: Original filename.

        Returns:
            Sanitized filename.
        """
        # Remove or replace invalid characters
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            filename = filename.replace(char, "_")

        # Limit length
        if len(filename) > 200:
            name = Path(filename).stem[:190]
            ext = Path(filename).suffix
            filename = name + ext

        return filename

    def download_attachment(
        self,
        email: EmailData,
        attachment: Attachment,
        target_folder: Path,
    ) -> DownloadResult:
        """Download a single attachment.

        Args:
            email: Email containing the attachment.
            attachment: Attachment to download.
            target_folder: Folder to save to.

        Returns:
            DownloadResult with status and filepath.
        """
        if not self._is_allowed_type(attachment.filename):
            return DownloadResult(
                success=False,
                error=f"File type not allowed: {attachment.filename}",
                attachment=attachment,
            )

        try:
            # Fetch attachment data
            data = self.gmail_client.get_attachment(
                email.message_id, attachment.attachment_id
            )

            # Sanitize filename and create path
            filename = self._sanitize_filename(attachment.filename)
            filepath = target_folder / filename

            # Handle duplicate filenames
            counter = 1
            while filepath.exists():
                name = Path(filename).stem
                ext = Path(filename).suffix
                filepath = target_folder / f"{name}_{counter}{ext}"
                counter += 1

            # Ensure folder exists
            target_folder.mkdir(parents=True, exist_ok=True)

            # Write file
            with open(filepath, "wb") as f:
                f.write(data)

            self.logger.debug(f"Downloaded: {filepath}")

            return DownloadResult(
                success=True,
                filepath=filepath,
                attachment=attachment,
            )

        except Exception as e:
            self.logger.error(f"Failed to download {attachment.filename}: {e}")
            return DownloadResult(
                success=False,
                error=str(e),
                attachment=attachment,
            )

    def download_all_attachments(
        self,
        email: EmailData,
        target_folder: Path,
        prefer_pdf: bool = True,
    ) -> list[DownloadResult]:
        """Download all allowed attachments from an email.

        Args:
            email: Email to download from.
            target_folder: Folder to save to.
            prefer_pdf: If True and PDFs exist, only download PDFs.

        Returns:
            List of DownloadResults.
        """
        results = []

        if not email.attachments:
            return results

        attachments_to_download = email.attachments

        # If prefer_pdf and there are PDFs, only download PDFs
        if prefer_pdf:
            pdf_attachments = email.pdf_attachments
            if pdf_attachments:
                attachments_to_download = pdf_attachments

        for attachment in attachments_to_download:
            result = self.download_attachment(email, attachment, target_folder)
            results.append(result)

        return results

    def download_first_pdf(
        self,
        email: EmailData,
        target_folder: Path,
    ) -> Optional[DownloadResult]:
        """Download just the first PDF attachment.

        Args:
            email: Email to download from.
            target_folder: Folder to save to.

        Returns:
            DownloadResult or None if no PDF found.
        """
        pdf_attachments = email.pdf_attachments

        if not pdf_attachments:
            return None

        return self.download_attachment(email, pdf_attachments[0], target_folder)
