"""Markdown table generation for VAT records."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from vat_automation.models.record import Record
from vat_automation.utils.logger import get_logger


@dataclass
class NewProviderInfo:
    """Information about a newly detected provider."""

    name: str
    domain: str
    sender_email: str
    subject: str
    current_cost_type: str = "UNKNOWN"


class MarkdownGenerator:
    """Generates and manages Markdown files for VAT records."""

    def __init__(self):
        """Initialize MarkdownGenerator."""
        self.logger = get_logger()

    def generate_records_table(
        self,
        records: list[Record],
        new_providers: Optional[list[NewProviderInfo]] = None,
    ) -> str:
        """Generate a Markdown table from records.

        Args:
            records: List of Record objects.
            new_providers: List of newly detected providers.

        Returns:
            Markdown table string.
        """
        if not records:
            return "No records found.\n"

        lines = [
            f"# VAT Purchase Evidence - {records[0].id[:7]}",
            "",
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            Record.markdown_header(),
        ]

        for record in records:
            lines.append(record.to_markdown_row())

        lines.append("")
        lines.append(f"Total records: {len(records)}")

        # Add legend for review flags
        review_count = sum(1 for r in records if r.needs_review and not r.is_placeholder)
        placeholder_count = sum(1 for r in records if r.is_placeholder)

        if review_count > 0:
            lines.append("")
            lines.append(f"⚠️ Items needing review: {review_count}")

        if placeholder_count > 0:
            lines.append("")
            lines.append(f"📝 Manual entry required: {placeholder_count}")
            lines.append("   (Please download invoices manually and fill in details)")

        # Add new providers section
        if new_providers:
            lines.append("")
            lines.append("---")
            lines.append("")
            lines.append("## ⚠️ New Providers Detected - Action Required")
            lines.append("")
            lines.append("The following providers were **auto-added** to `config/reference_data.yaml` with `cost_type: \"UNKNOWN\"`.")
            lines.append("**Please update their `cost_type` manually.**")
            lines.append("")
            lines.append("| Provider | Domain | Email | Subject |")
            lines.append("|----------|--------|-------|---------|")

            for np in new_providers:
                subject_short = np.subject[:40] + "..." if len(np.subject) > 40 else np.subject
                lines.append(f"| {np.name} | {np.domain} | {np.sender_email} | {subject_short} |")

            lines.append("")
            lines.append("**Available cost types:** `R&D`, `서버`, `마케팅`, `IT`, `임대료`, `사무실`, `ETC`")

        return "\n".join(lines)

    def write_records_file(
        self,
        filepath: Path,
        records: list[Record],
        new_providers: Optional[list[NewProviderInfo]] = None,
    ) -> None:
        """Write records to a Markdown file.

        Args:
            filepath: Path to output file.
            records: List of records to write.
            new_providers: List of newly detected providers.
        """
        content = self.generate_records_table(records, new_providers)

        filepath.parent.mkdir(parents=True, exist_ok=True)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        self.logger.info(f"Wrote {len(records)} records to {filepath}")

    def append_record(self, filepath: Path, record: Record) -> None:
        """Append a single record to existing file.

        Args:
            filepath: Path to records file.
            record: Record to append.
        """
        if not filepath.exists():
            # Create new file with just this record
            self.write_records_file(filepath, [record])
            return

        # Read existing content and append
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        # Find the end of the table (before "Total records" line)
        lines = content.split("\n")
        insert_idx = len(lines)

        for i, line in enumerate(lines):
            if line.startswith("Total records:") or line.startswith("⚠️"):
                insert_idx = i
                break

        # Insert new record
        lines.insert(insert_idx, record.to_markdown_row())

        # Update total count
        for i, line in enumerate(lines):
            if line.startswith("Total records:"):
                count = int(line.split(":")[1].strip()) + 1
                lines[i] = f"Total records: {count}"
                break

        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        self.logger.debug(f"Appended record {record.id} to {filepath}")


class FailureLogger:
    """Logs failures to a Markdown file for manual follow-up."""

    def __init__(self):
        """Initialize FailureLogger."""
        self.logger = get_logger()

    def generate_header(self, year_month: str) -> str:
        """Generate failure log header.

        Args:
            year_month: Month in YYYY-MM format.

        Returns:
            Header string.
        """
        return f"""# Failures Log - {year_month}

Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## Download Failures

| ID | Date | Provider | Error | Email Subject | Action Required |
|----|------|----------|-------|---------------|-----------------|
"""

    def format_failure_row(
        self,
        record_id: str,
        date: str,
        provider: str,
        error: str,
        subject: str,
        action: str,
    ) -> str:
        """Format a failure as a table row.

        Args:
            record_id: Record ID.
            date: Date string.
            provider: Provider name.
            error: Error message.
            subject: Email subject.
            action: Required action.

        Returns:
            Markdown table row.
        """
        # Truncate long fields
        subject = subject[:40] + "..." if len(subject) > 40 else subject
        error = error[:30] + "..." if len(error) > 30 else error

        return f"| {record_id} | {date} | {provider} | {error} | {subject} | {action} |"

    def write_failures(
        self,
        filepath: Path,
        year_month: str,
        failures: list[dict],
    ) -> None:
        """Write failures to file.

        Args:
            filepath: Path to failures file.
            year_month: Month in YYYY-MM format.
            failures: List of failure dicts with keys:
                      record_id, date, provider, error, subject, action
        """
        content = self.generate_header(year_month)

        for failure in failures:
            content += self.format_failure_row(**failure) + "\n"

        content += f"\nTotal failures: {len(failures)}\n"

        filepath.parent.mkdir(parents=True, exist_ok=True)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        self.logger.info(f"Wrote {len(failures)} failures to {filepath}")

    def append_failure(self, filepath: Path, year_month: str, failure: dict) -> None:
        """Append a single failure to existing file.

        Args:
            filepath: Path to failures file.
            year_month: Month in YYYY-MM format.
            failure: Failure dict.
        """
        if not filepath.exists():
            self.write_failures(filepath, year_month, [failure])
            return

        with open(filepath, "a", encoding="utf-8") as f:
            f.write(self.format_failure_row(**failure) + "\n")

        self.logger.debug(f"Appended failure for {failure.get('record_id')} to {filepath}")
