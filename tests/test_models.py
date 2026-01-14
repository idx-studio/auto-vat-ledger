"""Tests for data models."""

from datetime import date, datetime

import pytest

from vat_automation.models.email_data import Attachment, EmailData
from vat_automation.models.record import Record, generate_record_id


class TestRecord:
    """Tests for Record model."""

    def test_create_record(self):
        """Test creating a basic record."""
        record = Record(
            id="2025-01-0001",
            date=date(2025, 1, 15),
            provider="AWS",
            cost_type="Cloud Infrastructure",
            description="AWS Monthly Bill - January 2025",
            total_amount="150.00",
            currency="USD",
        )

        assert record.id == "2025-01-0001"
        assert record.provider == "AWS"
        assert record.needs_review is False

    def test_record_with_review_flag(self):
        """Test record with needs_review flag."""
        record = Record(
            id="2025-01-0002",
            date=date(2025, 1, 20),
            provider="Unknown",
            cost_type="Uncategorized",
            description="Some invoice",
            needs_review=True,
            review_reason="No attachment found",
        )

        assert record.needs_review is True
        assert record.review_reason == "No attachment found"

    def test_to_markdown_row(self):
        """Test converting record to markdown row."""
        record = Record(
            id="2025-01-0001",
            date=date(2025, 1, 15),
            provider="AWS",
            cost_type="Cloud Infrastructure",
            description="AWS Bill",
            total_amount="150.00",
            currency="USD",
        )

        row = record.to_markdown_row()
        assert "2025-01-0001" in row
        assert "AWS" in row
        assert "150.00 USD" in row

    def test_to_markdown_row_with_review(self):
        """Test markdown row includes review flag."""
        record = Record(
            id="2025-01-0001",
            date=date(2025, 1, 15),
            provider="Unknown",
            cost_type="Uncategorized",
            description="Some invoice",
            needs_review=True,
        )

        row = record.to_markdown_row()
        assert "⚠️" in row

    def test_markdown_header(self):
        """Test markdown table header."""
        header = Record.markdown_header()
        assert "ID" in header
        assert "Date" in header
        assert "Provider" in header
        assert "|--" in header


class TestGenerateRecordId:
    """Tests for record ID generation."""

    def test_generate_id_basic(self):
        """Test basic ID generation."""
        record_id = generate_record_id("2025-01", 1)
        assert record_id == "2025-01-0001"

    def test_generate_id_padding(self):
        """Test ID generation with proper zero-padding."""
        assert generate_record_id("2025-01", 1) == "2025-01-0001"
        assert generate_record_id("2025-01", 99) == "2025-01-0099"
        assert generate_record_id("2025-01", 100) == "2025-01-0100"
        assert generate_record_id("2025-01", 1000) == "2025-01-1000"


class TestEmailData:
    """Tests for EmailData model."""

    def test_create_email_data(self):
        """Test creating basic email data."""
        email = EmailData(
            message_id="abc123",
            thread_id="thread123",
            sender="billing@aws.amazon.com",
            sender_name="AWS Billing",
            subject="Your AWS Invoice",
            date=datetime(2025, 1, 15, 10, 30, 0),
        )

        assert email.message_id == "abc123"
        assert email.sender == "billing@aws.amazon.com"

    def test_sender_domain(self):
        """Test extracting sender domain."""
        email = EmailData(
            message_id="abc123",
            thread_id="thread123",
            sender="billing@aws.amazon.com",
            sender_name="AWS",
            subject="Invoice",
            date=datetime(2025, 1, 15),
        )

        assert email.sender_domain == "aws.amazon.com"

    def test_sender_domain_no_at(self):
        """Test sender_domain with invalid email."""
        email = EmailData(
            message_id="abc123",
            thread_id="thread123",
            sender="invalid",
            sender_name="",
            subject="",
            date=datetime(2025, 1, 15),
        )

        assert email.sender_domain == ""

    def test_has_attachments(self):
        """Test has_attachments property."""
        email_without = EmailData(
            message_id="abc123",
            thread_id="thread123",
            sender="test@example.com",
            sender_name="",
            subject="",
            date=datetime(2025, 1, 15),
        )
        assert email_without.has_attachments is False

        email_with = EmailData(
            message_id="abc123",
            thread_id="thread123",
            sender="test@example.com",
            sender_name="",
            subject="",
            date=datetime(2025, 1, 15),
            attachments=[
                Attachment(
                    attachment_id="att1",
                    filename="invoice.pdf",
                    mime_type="application/pdf",
                )
            ],
        )
        assert email_with.has_attachments is True

    def test_pdf_attachments(self):
        """Test filtering PDF attachments."""
        email = EmailData(
            message_id="abc123",
            thread_id="thread123",
            sender="test@example.com",
            sender_name="",
            subject="",
            date=datetime(2025, 1, 15),
            attachments=[
                Attachment(
                    attachment_id="att1",
                    filename="invoice.pdf",
                    mime_type="application/pdf",
                ),
                Attachment(
                    attachment_id="att2",
                    filename="logo.png",
                    mime_type="image/png",
                ),
                Attachment(
                    attachment_id="att3",
                    filename="receipt.PDF",
                    mime_type="application/octet-stream",
                ),
            ],
        )

        pdfs = email.pdf_attachments
        assert len(pdfs) == 2
        assert all("pdf" in att.filename.lower() for att in pdfs)

    def test_dedup_hash(self):
        """Test deduplication hash generation."""
        email1 = EmailData(
            message_id="abc123",
            thread_id="thread123",
            sender="billing@aws.amazon.com",
            sender_name="AWS",
            subject="Your AWS Invoice",
            date=datetime(2025, 1, 15, 10, 30, 0),
        )

        email2 = EmailData(
            message_id="xyz789",
            thread_id="thread789",
            sender="billing@aws.amazon.com",
            sender_name="AWS Billing",
            subject="Your AWS Invoice",
            date=datetime(2025, 1, 15, 14, 0, 0),  # Different time, same date
        )

        # Same subject, date, sender should produce same hash
        assert email1.get_dedup_hash() == email2.get_dedup_hash()

    def test_dedup_hash_different_subject(self):
        """Test dedup hash differs for different subjects."""
        email1 = EmailData(
            message_id="abc123",
            thread_id="thread123",
            sender="billing@aws.amazon.com",
            sender_name="AWS",
            subject="Invoice January",
            date=datetime(2025, 1, 15),
        )

        email2 = EmailData(
            message_id="xyz789",
            thread_id="thread789",
            sender="billing@aws.amazon.com",
            sender_name="AWS",
            subject="Invoice February",
            date=datetime(2025, 1, 15),
        )

        assert email1.get_dedup_hash() != email2.get_dedup_hash()
