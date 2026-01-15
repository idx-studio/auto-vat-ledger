"""Main processor orchestrating the VAT evidence collection workflow."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from vat_automation.config import (
    AppConfig,
    NewProvider,
    ReferenceData,
    add_new_providers_to_yaml,
)
from vat_automation.gmail.auth import GmailAuth
from vat_automation.gmail.client import GmailClient
from vat_automation.gmail.parser import parse_gmail_message
from vat_automation.models.email_data import EmailData
from vat_automation.models.record import Record, generate_record_id
from vat_automation.output.downloader import AttachmentDownloader
from vat_automation.output.folder import FolderManager
from vat_automation.output.markdown import FailureLogger, MarkdownGenerator, NewProviderInfo
from vat_automation.processing.deduplicator import Deduplicator
from vat_automation.processing.extractor import DataExtractor
from vat_automation.processing.matcher import EmailMatcher
from vat_automation.utils.logger import get_logger


@dataclass
class ProcessingStats:
    """Statistics from a processing run."""

    emails_found: int = 0
    emails_matched: int = 0
    emails_processed: int = 0
    duplicates_skipped: int = 0
    attachments_downloaded: int = 0
    download_failures: int = 0
    records_created: int = 0
    needs_review: int = 0
    new_providers: int = 0
    placeholders_created: int = 0


@dataclass
class ProcessingResult:
    """Result of a processing run."""

    success: bool
    stats: ProcessingStats = field(default_factory=ProcessingStats)
    records: list[Record] = field(default_factory=list)
    failures: list[dict] = field(default_factory=list)
    error: Optional[str] = None


class VATProcessor:
    """Main processor for VAT evidence collection."""

    def __init__(
        self,
        config: AppConfig,
        ref_data: ReferenceData,
        dry_run: bool = False,
    ):
        """Initialize VATProcessor.

        Args:
            config: Application configuration.
            ref_data: Reference data for matching.
            dry_run: If True, don't download files.
        """
        self.config = config
        self.ref_data = ref_data
        self.dry_run = dry_run
        self.logger = get_logger()
        self.console = Console()

        # Initialize components
        self.gmail_auth = GmailAuth(config.paths.credentials_dir)
        self.folder_manager = FolderManager(config.paths.base_folder)
        self.markdown_gen = MarkdownGenerator()
        self.failure_logger = FailureLogger()
        self.matcher = EmailMatcher(ref_data, config.processing.min_match_score)
        self.extractor = DataExtractor(ref_data)
        self.deduplicator = Deduplicator()

    def _fetch_emails_from_account(
        self,
        account_name: str,
        token_file: str,
        year_month: str,
    ) -> list[EmailData]:
        """Fetch and parse emails from a single account.

        Args:
            account_name: Name of the account.
            token_file: Token filename.
            year_month: Target month.

        Returns:
            List of parsed EmailData objects.
        """
        self.logger.info(f"Fetching emails from account: {account_name}")

        client = GmailClient.from_auth(self.gmail_auth, token_file, account_name)

        # Search for purchase evidence
        messages = client.search_purchase_evidence(
            year_month,
            self.ref_data,
            self.config.processing.blocked_senders,
        )

        # Fetch and parse each message
        emails = []
        for msg in messages:
            try:
                full_msg = client.get_message(msg["id"])
                email_data = parse_gmail_message(full_msg, account_name)
                emails.append(email_data)
            except Exception as e:
                self.logger.warning(f"Failed to parse message {msg['id']}: {e}")

        return emails

    def _create_record(
        self,
        email: EmailData,
        match_result,
        record_id: str,
    ) -> Record:
        """Create a Record from email and match data.

        Args:
            email: Email data.
            match_result: Match result from matcher.
            record_id: Generated record ID.

        Returns:
            Record object.
        """
        # Extract data
        amount, currency = self.extractor.extract_amount(email)
        record_date = self.extractor.extract_date(email)
        description = self.extractor.generate_description(email, match_result)
        provider = self.extractor.extract_provider_name(email, match_result)

        # Check if needs review
        needs_review = False
        review_reason = None

        if not email.has_attachments:
            needs_review = True
            review_reason = "No attachment found"

        return Record(
            id=record_id,
            date=record_date,
            provider=provider,
            cost_type=match_result.cost_type,
            description=description,
            total_amount=amount,
            currency=currency,
            needs_review=needs_review,
            review_reason=review_reason,
            email_id=email.message_id,
            account_name=email.account_name,
        )

    def _process_single_email(
        self,
        email: EmailData,
        match_result,
        year_month: str,
        sequence: int,
        gmail_clients: dict[str, GmailClient],
    ) -> tuple[Optional[Record], Optional[dict]]:
        """Process a single matched email.

        Args:
            email: Email to process.
            match_result: Match result.
            year_month: Target month.
            sequence: Sequence number for ID.
            gmail_clients: Dict of account_name -> GmailClient.

        Returns:
            Tuple of (Record or None, failure dict or None).
        """
        record_id = generate_record_id(year_month, sequence)

        # Create record
        record = self._create_record(email, match_result, record_id)

        # Create folder for this record
        record_folder = self.folder_manager.ensure_record_folder(year_month, record_id)

        # Download attachments (unless dry run)
        failure = None

        if not self.dry_run and email.has_attachments:
            client = gmail_clients.get(email.account_name)
            if client:
                downloader = AttachmentDownloader(
                    client, self.config.processing.attachment_types
                )
                results = downloader.download_all_attachments(email, record_folder)

                # Check for failures
                successful = [r for r in results if r.success]
                failed = [r for r in results if not r.success]

                if successful:
                    record.attachment_path = str(successful[0].filepath)

                if failed:
                    failure = {
                        "record_id": record_id,
                        "date": record.date.isoformat(),
                        "provider": record.provider,
                        "error": failed[0].error or "Download failed",
                        "subject": email.subject,
                        "action": "Manual download required",
                    }

        return record, failure

    def process(
        self,
        year_month: str,
        account_filter: Optional[str] = None,
    ) -> ProcessingResult:
        """Run the full processing pipeline.

        Args:
            year_month: Target month in YYYY-MM format.
            account_filter: If set, only process this account.

        Returns:
            ProcessingResult with stats and records.
        """
        result = ProcessingResult(success=True)

        try:
            # Ensure folders exist
            self.folder_manager.ensure_month_folder(year_month)

            # Determine which accounts to process
            accounts = self.config.accounts
            if account_filter:
                accounts = [a for a in accounts if a.name == account_filter]

            # Fetch emails from all accounts
            all_emails: list[EmailData] = []
            gmail_clients: dict[str, GmailClient] = {}

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=self.console,
            ) as progress:
                for account in accounts:
                    task = progress.add_task(
                        f"Fetching from {account.name}...", total=None
                    )
                    emails = self._fetch_emails_from_account(
                        account.name, account.token_file, year_month
                    )
                    all_emails.extend(emails)
                    result.stats.emails_found += len(emails)

                    # Keep client for downloads
                    gmail_clients[account.name] = GmailClient.from_auth(
                        self.gmail_auth, account.token_file, account.name
                    )
                    progress.update(task, completed=True)

            self.console.print(f"Found {result.stats.emails_found} emails total")

            # Deduplicate
            unique_emails = self.deduplicator.filter_duplicates(all_emails)
            result.stats.duplicates_skipped = len(all_emails) - len(unique_emails)

            if result.stats.duplicates_skipped > 0:
                self.console.print(
                    f"Skipped {result.stats.duplicates_skipped} duplicates"
                )

            # Match emails
            matches = self.matcher.filter_matches(unique_emails)
            result.stats.emails_matched = len(matches)

            self.console.print(f"Matched {result.stats.emails_matched} emails")

            if not matches:
                self.console.print("[yellow]No matching emails found.[/yellow]")
                return result

            # Get starting sequence number
            sequence = self.folder_manager.get_next_sequence(year_month)

            # Track new providers
            new_providers_map: dict[str, NewProviderInfo] = {}

            # Process each match
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=self.console,
            ) as progress:
                task = progress.add_task("Processing emails...", total=len(matches))

                for email, match_result in matches:
                    record, failure = self._process_single_email(
                        email, match_result, year_month, sequence, gmail_clients
                    )

                    if record:
                        result.records.append(record)
                        result.stats.records_created += 1

                        if record.needs_review:
                            result.stats.needs_review += 1

                        if record.attachment_path:
                            result.stats.attachments_downloaded += 1

                    if failure:
                        result.failures.append(failure)
                        result.stats.download_failures += 1

                    # Track new providers (dedupe by domain)
                    if match_result.is_new_provider and match_result.sender_domain:
                        domain = match_result.sender_domain.lower()
                        if domain not in new_providers_map:
                            new_providers_map[domain] = NewProviderInfo(
                                name=match_result.sender_domain,
                                domain=domain,
                                sender_email=match_result.sender_email,
                                subject=email.subject,
                                current_cost_type="UNKNOWN",
                            )

                    sequence += 1
                    result.stats.emails_processed += 1
                    progress.advance(task)

            # Get list of new providers
            new_providers_list = list(new_providers_map.values())
            result.stats.new_providers = len(new_providers_list)

            # Create placeholder records for expected providers not found
            found_providers = {r.provider.lower() for r in result.records}
            for expected in self.ref_data.expected_monthly_providers:
                if expected.name.lower() not in found_providers:
                    # Create placeholder record
                    placeholder_id = generate_record_id(year_month, sequence)
                    placeholder = Record(
                        id=placeholder_id,
                        date=None,
                        provider=expected.name,
                        cost_type=expected.cost_type,
                        description="",
                        needs_review=True,
                        review_reason="No email found - please add invoice manually",
                        is_placeholder=True,
                    )
                    result.records.append(placeholder)
                    result.stats.placeholders_created += 1
                    result.stats.needs_review += 1

                    # Create folder for placeholder
                    self.folder_manager.ensure_record_folder(year_month, placeholder_id)

                    sequence += 1

            if result.stats.placeholders_created > 0:
                self.console.print(
                    f"[cyan]Created {result.stats.placeholders_created} placeholder(s) for expected providers[/cyan]"
                )

            # Auto-add new providers to reference_data.yaml
            if new_providers_list and not self.dry_run:
                ref_path = Path(__file__).parent.parent / "config" / "reference_data.yaml"
                providers_to_add = [
                    NewProvider(
                        name=np.name,
                        domain=np.domain,
                        sender_email=np.sender_email,
                        subject=np.subject,
                    )
                    for np in new_providers_list
                ]
                added_count = add_new_providers_to_yaml(ref_path, providers_to_add)
                if added_count > 0:
                    self.console.print(
                        f"[yellow]⚠️ Added {added_count} new providers to reference_data.yaml[/yellow]"
                    )

            # Write output files
            records_file = self.folder_manager.get_records_file_path(year_month)
            self.markdown_gen.write_records_file(
                records_file, result.records, new_providers_list if new_providers_list else None
            )
            self.console.print(f"Wrote records to: {records_file}")

            if result.failures:
                failures_file = self.folder_manager.get_failures_file_path(year_month)
                self.failure_logger.write_failures(
                    failures_file, year_month, result.failures
                )
                self.console.print(f"Wrote failures to: {failures_file}")

            # Summary
            self.console.print("\n[bold]Summary:[/bold]")
            self.console.print(f"  Records created: {result.stats.records_created}")
            self.console.print(
                f"  Attachments downloaded: {result.stats.attachments_downloaded}"
            )
            if result.stats.placeholders_created > 0:
                self.console.print(
                    f"  [cyan]Placeholders (manual entry): {result.stats.placeholders_created}[/cyan]"
                )
            if result.stats.needs_review > 0:
                self.console.print(
                    f"  [yellow]Needs review: {result.stats.needs_review}[/yellow]"
                )
            if result.stats.download_failures > 0:
                self.console.print(
                    f"  [red]Download failures: {result.stats.download_failures}[/red]"
                )
            if result.stats.new_providers > 0:
                self.console.print(
                    f"  [yellow]⚠️ New providers detected: {result.stats.new_providers}[/yellow]"
                )
                self.console.print(
                    "     Please update cost_type in config/reference_data.yaml"
                )

        except Exception as e:
            self.logger.error(f"Processing failed: {e}")
            result.success = False
            result.error = str(e)

        return result
