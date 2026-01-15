"""Email matching logic for purchase evidence detection."""

import re
from dataclasses import dataclass
from typing import Optional

from vat_automation.config import ProviderConfig, ReferenceData
from vat_automation.models.email_data import EmailData
from vat_automation.utils.logger import get_logger


@dataclass
class MatchResult:
    """Result of email matching.

    Attributes:
        is_match: Whether the email is a match.
        score: Match score (0.0 to 1.0).
        provider: Matched provider (if any).
        cost_type: Determined cost type.
        matched_keywords: Keywords that matched.
        is_new_provider: Whether this is an unknown/new provider.
        sender_domain: Sender's domain for new provider tracking.
        sender_email: Full sender email address.
        rejected_reason: Reason if rejected (for debugging).
    """

    is_match: bool
    score: float
    provider: Optional[str] = None
    cost_type: str = "ETC"
    matched_keywords: list[str] = None
    is_new_provider: bool = False
    sender_domain: str = ""
    sender_email: str = ""
    rejected_reason: Optional[str] = None

    def __post_init__(self):
        if self.matched_keywords is None:
            self.matched_keywords = []


class EmailMatcher:
    """Matches emails against reference data to identify purchase evidence."""

    def __init__(self, ref_data: ReferenceData, min_score: float = 0.3):
        """Initialize EmailMatcher.

        Args:
            ref_data: Reference data with providers and keywords.
            min_score: Minimum score threshold for a match.
        """
        self.ref_data = ref_data
        self.min_score = min_score
        self.logger = get_logger()

    def _match_provider(self, email: EmailData) -> Optional[ProviderConfig]:
        """Try to match email to a known provider.

        Args:
            email: Email data to match.

        Returns:
            Matched ProviderConfig or None.
        """
        sender_domain = email.sender_domain.lower()
        subject_lower = email.subject.lower()
        body_lower = email.body_text.lower()

        for provider in self.ref_data.providers:
            # Check domain match
            for domain in provider.domains:
                if domain.lower() in sender_domain:
                    return provider

            # Check keyword match in subject or body
            for keyword in provider.keywords:
                keyword_lower = keyword.lower()
                if keyword_lower in subject_lower or keyword_lower in body_lower:
                    return provider

        return None

    def _check_negative_keywords(self, email: EmailData) -> Optional[str]:
        """Check if email contains negative keywords.

        Args:
            email: Email data to check.

        Returns:
            Matched negative keyword if found, None otherwise.
        """
        subject_lower = email.subject.lower()
        body_lower = email.body_text.lower()
        content = f"{subject_lower} {body_lower}"

        for neg_keyword in self.ref_data.negative_keywords:
            if neg_keyword.lower() in content:
                return neg_keyword

        return None

    def _calculate_keyword_score(self, email: EmailData) -> tuple[float, list[str]]:
        """Calculate keyword match score.

        Args:
            email: Email data to analyze.

        Returns:
            Tuple of (score, matched_keywords).
        """
        subject_lower = email.subject.lower()
        body_lower = email.body_text.lower()
        content = f"{subject_lower} {body_lower}"

        matched = []

        # Primary keywords (higher weight)
        primary_matches = 0
        for keyword in self.ref_data.keywords_primary:
            if keyword.lower() in content:
                primary_matches += 1
                matched.append(keyword)

        # Secondary keywords (lower weight)
        secondary_matches = 0
        for keyword in self.ref_data.keywords_secondary:
            if keyword.lower() in content:
                secondary_matches += 1
                matched.append(keyword)

        # Calculate score
        # Primary keywords: 0.25 each (max 0.75)
        # Secondary keywords: 0.1 each (max 0.2)
        score = min(primary_matches * 0.25, 0.75) + min(secondary_matches * 0.1, 0.2)

        return min(score, 1.0), matched

    def _determine_cost_type(self, email: EmailData, provider: Optional[ProviderConfig]) -> str:
        """Determine cost type for the email.

        Args:
            email: Email data.
            provider: Matched provider (if any).

        Returns:
            Cost type string.
        """
        # If provider matched, use provider's cost type
        if provider:
            return provider.cost_type

        # Try to match using cost type rules
        content = f"{email.subject} {email.body_text}".lower()

        for rule in self.ref_data.cost_type_rules:
            if re.search(rule.pattern, content, re.IGNORECASE):
                return rule.cost_type

        # Default
        return self.ref_data.cost_type_default

    def match(self, email: EmailData) -> MatchResult:
        """Match an email against reference data.

        Args:
            email: Email data to match.

        Returns:
            MatchResult with match details.
        """
        # Check for negative keywords first (early rejection)
        neg_keyword = self._check_negative_keywords(email)
        if neg_keyword:
            return MatchResult(
                is_match=False,
                score=0.0,
                rejected_reason=f"Negative keyword: {neg_keyword}",
                sender_domain=email.sender_domain,
                sender_email=email.sender,
            )

        # Try to match provider
        provider = self._match_provider(email)
        provider_name = provider.name if provider else None

        # Calculate keyword score
        keyword_score, matched_keywords = self._calculate_keyword_score(email)

        # Start with keyword score
        score = keyword_score

        # Provider match adds to score
        if provider:
            score = min(score + 0.3, 1.0)

        # Attachment bonus: emails with PDF attachments are more likely invoices
        if email.has_attachments:
            pdf_count = len(email.pdf_attachments)
            if pdf_count > 0:
                score = min(score + 0.2, 1.0)  # PDF attachment bonus
            else:
                score = min(score + 0.1, 1.0)  # Any attachment bonus

        # Penalty for no attachments (unless from known provider)
        # Unknown providers without attachments are likely not invoices
        if not provider and not email.has_attachments:
            score = max(score - 0.2, 0.0)

        # Determine cost type
        cost_type = self._determine_cost_type(email, provider)

        # Check if it's a match
        is_match = score >= self.min_score

        # Additional filter: if no provider and no attachments, require higher score
        if is_match and not provider and not email.has_attachments:
            if score < 0.5:
                is_match = False

        # Determine if this is a new/unknown provider
        # A new provider is when we have a keyword match but no known provider
        is_new_provider = is_match and provider is None

        # For new providers, use domain as provider name
        if is_new_provider and not provider_name:
            provider_name = email.sender_domain or "Unknown"
            cost_type = "UNKNOWN"

        return MatchResult(
            is_match=is_match,
            score=score,
            provider=provider_name,
            cost_type=cost_type,
            matched_keywords=matched_keywords,
            is_new_provider=is_new_provider,
            sender_domain=email.sender_domain,
            sender_email=email.sender,
        )

    def filter_matches(self, emails: list[EmailData]) -> list[tuple[EmailData, MatchResult]]:
        """Filter emails to only those that match.

        Args:
            emails: List of emails to filter.

        Returns:
            List of (email, match_result) tuples for matches only.
        """
        matches = []
        rejected_count = 0

        for email in emails:
            result = self.match(email)
            if result.is_match:
                matches.append((email, result))
                self.logger.debug(
                    f"Matched: {email.subject[:50]}... "
                    f"(score={result.score:.2f}, provider={result.provider})"
                )
            elif result.rejected_reason:
                rejected_count += 1
                self.logger.debug(
                    f"Rejected: {email.subject[:40]}... ({result.rejected_reason})"
                )

        self.logger.info(
            f"Matched {len(matches)} of {len(emails)} emails "
            f"({rejected_count} rejected by negative keywords)"
        )
        return matches
