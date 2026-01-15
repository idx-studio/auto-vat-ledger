"""Gmail API client wrapper."""

from datetime import date, datetime
from typing import Optional

from googleapiclient.discovery import Resource

from vat_automation.config import ReferenceData
from vat_automation.gmail.auth import GmailAuth
from vat_automation.utils.logger import get_logger


class GmailClient:
    """Wrapper for Gmail API operations.

    Provides methods to search and fetch emails from a Gmail account.
    """

    def __init__(self, service: Resource, account_name: str = ""):
        """Initialize GmailClient.

        Args:
            service: Gmail API service resource.
            account_name: Name of the account for logging.
        """
        self.service = service
        self.account_name = account_name
        self.logger = get_logger()

    @classmethod
    def from_auth(
        cls, gmail_auth: GmailAuth, token_file: str, account_name: str = ""
    ) -> "GmailClient":
        """Create GmailClient from authentication.

        Args:
            gmail_auth: GmailAuth instance.
            token_file: Token filename for this account.
            account_name: Name of the account.

        Returns:
            Configured GmailClient.
        """
        service = gmail_auth.get_gmail_service(token_file)
        return cls(service, account_name)

    def build_search_query(
        self,
        year_month: str,
        keywords: list[str],
        blocked_senders: list[str] | None = None,
        provider_domains: list[str] | None = None,
    ) -> str:
        """Build Gmail search query for purchase evidence.

        Args:
            year_month: Target month in YYYY-MM format.
            keywords: List of keywords to search for.
            blocked_senders: List of sender emails to exclude.
            provider_domains: List of provider domains to search by sender.

        Returns:
            Gmail search query string.
        """
        # Parse year and month
        year, month = year_month.split("-")
        year = int(year)
        month = int(month)

        # Calculate date range for the month
        start_date = date(year, month, 1)
        if month == 12:
            end_date = date(year + 1, 1, 1)
        else:
            end_date = date(year, month + 1, 1)

        # Build query parts
        query_parts = []

        # Date range
        query_parts.append(f"after:{start_date.strftime('%Y/%m/%d')}")
        query_parts.append(f"before:{end_date.strftime('%Y/%m/%d')}")

        # Build combined search: keywords OR provider domains
        search_conditions = []

        # Keywords (OR combined)
        if keywords:
            keyword_query = " OR ".join(f'"{kw}"' for kw in keywords)
            search_conditions.append(f"({keyword_query})")

        # Provider domains (OR combined) - search by sender domain
        if provider_domains:
            domain_query = " OR ".join(f"from:{domain}" for domain in provider_domains)
            search_conditions.append(f"({domain_query})")

        # Combine keywords and domains with OR
        if search_conditions:
            combined = " OR ".join(search_conditions)
            query_parts.append(f"({combined})")

        # Exclude blocked senders
        if blocked_senders:
            for sender in blocked_senders:
                query_parts.append(f"-from:{sender}")

        query = " ".join(query_parts)
        self.logger.debug(f"Built search query: {query}")
        return query

    def search_messages(
        self,
        query: str,
        max_results: int = 100,
    ) -> list[dict]:
        """Search for messages matching query.

        Args:
            query: Gmail search query.
            max_results: Maximum number of results to return.

        Returns:
            List of message metadata dicts with 'id' and 'threadId'.
        """
        messages = []
        page_token = None

        while len(messages) < max_results:
            try:
                result = (
                    self.service.users()
                    .messages()
                    .list(
                        userId="me",
                        q=query,
                        maxResults=min(100, max_results - len(messages)),
                        pageToken=page_token,
                    )
                    .execute()
                )

                if "messages" in result:
                    messages.extend(result["messages"])

                page_token = result.get("nextPageToken")
                if not page_token:
                    break

            except Exception as e:
                self.logger.error(f"Error searching messages: {e}")
                break

        self.logger.info(
            f"[{self.account_name}] Found {len(messages)} messages matching query"
        )
        return messages

    def get_message(self, message_id: str, format: str = "full") -> dict:
        """Get a single message by ID.

        Args:
            message_id: Gmail message ID.
            format: Message format ('full', 'metadata', 'minimal', 'raw').

        Returns:
            Message data dict.
        """
        try:
            return (
                self.service.users()
                .messages()
                .get(userId="me", id=message_id, format=format)
                .execute()
            )
        except Exception as e:
            self.logger.error(f"Error fetching message {message_id}: {e}")
            raise

    def get_attachment(self, message_id: str, attachment_id: str) -> bytes:
        """Get attachment data.

        Args:
            message_id: Gmail message ID.
            attachment_id: Attachment ID.

        Returns:
            Attachment data as bytes.
        """
        import base64

        try:
            attachment = (
                self.service.users()
                .messages()
                .attachments()
                .get(userId="me", messageId=message_id, id=attachment_id)
                .execute()
            )

            data = attachment.get("data", "")
            # Gmail uses URL-safe base64
            return base64.urlsafe_b64decode(data)

        except Exception as e:
            self.logger.error(
                f"Error fetching attachment {attachment_id} from message {message_id}: {e}"
            )
            raise

    def search_purchase_evidence(
        self,
        year_month: str,
        ref_data: ReferenceData,
        blocked_senders: list[str] | None = None,
        max_results: int = 100,
    ) -> list[dict]:
        """Search for purchase evidence emails.

        Convenience method that builds query from reference data and searches.

        Args:
            year_month: Target month in YYYY-MM format.
            ref_data: Reference data with keywords.
            blocked_senders: List of sender emails to exclude.
            max_results: Maximum number of results.

        Returns:
            List of message metadata dicts.
        """
        keywords = ref_data.get_all_keywords()

        # Don't use domain search - it's too broad
        # Keywords alone should find invoices from known providers
        query = self.build_search_query(
            year_month, keywords, blocked_senders, provider_domains=None
        )
        return self.search_messages(query, max_results)
