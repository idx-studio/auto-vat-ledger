"""Folder structure management for VAT receipts."""

from pathlib import Path

from vat_automation.utils.logger import get_logger


class FolderManager:
    """Manages the folder structure for downloaded receipts.

    Structure:
        <base_folder>/
            <YYYY-MM>/
                <YYYY-MM-0001>/
                    receipt.pdf
                <YYYY-MM-0002>/
                    invoice.pdf
                YYYY-MM_records.md
                failures.md
    """

    def __init__(self, base_folder: Path | str):
        """Initialize FolderManager.

        Args:
            base_folder: Base directory for receipts.
        """
        self.base_folder = Path(base_folder).expanduser()
        self.logger = get_logger()

    def ensure_base_folder(self) -> Path:
        """Ensure base folder exists.

        Returns:
            Path to base folder.
        """
        self.base_folder.mkdir(parents=True, exist_ok=True)
        return self.base_folder

    def get_month_folder(self, year_month: str) -> Path:
        """Get path to month folder.

        Args:
            year_month: Month in YYYY-MM format.

        Returns:
            Path to month folder.
        """
        return self.base_folder / year_month

    def ensure_month_folder(self, year_month: str) -> Path:
        """Ensure month folder exists.

        Args:
            year_month: Month in YYYY-MM format.

        Returns:
            Path to month folder.
        """
        folder = self.get_month_folder(year_month)
        folder.mkdir(parents=True, exist_ok=True)
        self.logger.debug(f"Ensured month folder: {folder}")
        return folder

    def get_record_folder(self, year_month: str, record_id: str) -> Path:
        """Get path to record folder.

        Args:
            year_month: Month in YYYY-MM format.
            record_id: Record ID (e.g., 2025-01-0001).

        Returns:
            Path to record folder.
        """
        return self.get_month_folder(year_month) / record_id

    def ensure_record_folder(self, year_month: str, record_id: str) -> Path:
        """Ensure record folder exists.

        Args:
            year_month: Month in YYYY-MM format.
            record_id: Record ID.

        Returns:
            Path to record folder.
        """
        folder = self.get_record_folder(year_month, record_id)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def get_records_file_path(self, year_month: str) -> Path:
        """Get path to records markdown file.

        Args:
            year_month: Month in YYYY-MM format.

        Returns:
            Path to records file.
        """
        return self.get_month_folder(year_month) / f"{year_month}_records.md"

    def get_failures_file_path(self, year_month: str) -> Path:
        """Get path to failures markdown file.

        Args:
            year_month: Month in YYYY-MM format.

        Returns:
            Path to failures file.
        """
        return self.get_month_folder(year_month) / "failures.md"

    def get_next_sequence(self, year_month: str) -> int:
        """Get next available sequence number for record IDs.

        Scans existing folders to find the highest sequence number.

        Args:
            year_month: Month in YYYY-MM format.

        Returns:
            Next sequence number (1-based).
        """
        month_folder = self.get_month_folder(year_month)

        if not month_folder.exists():
            return 1

        max_seq = 0
        prefix = f"{year_month}-"

        for item in month_folder.iterdir():
            if item.is_dir() and item.name.startswith(prefix):
                try:
                    seq = int(item.name[len(prefix):])
                    max_seq = max(max_seq, seq)
                except ValueError:
                    continue

        return max_seq + 1

    def cleanup_empty_folders(self, year_month: str) -> int:
        """Remove empty record folders.

        Args:
            year_month: Month in YYYY-MM format.

        Returns:
            Number of folders removed.
        """
        month_folder = self.get_month_folder(year_month)
        removed = 0

        if not month_folder.exists():
            return 0

        for item in month_folder.iterdir():
            if item.is_dir() and not any(item.iterdir()):
                item.rmdir()
                removed += 1
                self.logger.debug(f"Removed empty folder: {item}")

        return removed
