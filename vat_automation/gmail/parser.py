"""Email parsing utilities for Gmail messages."""

import base64
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Optional

from vat_automation.models.email_data import Attachment, EmailData
from vat_automation.utils.logger import get_logger


def decode_base64(data: str) -> str:
    """Decode base64 encoded string.

    Args:
        data: Base64 encoded string (URL-safe or standard).

    Returns:
        Decoded string.
    """
    try:
        # Gmail uses URL-safe base64
        decoded = base64.urlsafe_b64decode(data)
        # Try UTF-8 first, then fall back to other encodings
        for encoding in ["utf-8", "euc-kr", "cp949", "iso-8859-1"]:
            try:
                return decoded.decode(encoding)
            except UnicodeDecodeError:
                continue
        return decoded.decode("utf-8", errors="replace")
    except Exception:
        return ""


def strip_html(html: str) -> str:
    """Strip HTML tags and convert to plain text.

    Args:
        html: HTML content.

    Returns:
        Plain text content.
    """
    # Remove script and style elements
    html = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.DOTALL | re.IGNORECASE)

    # Replace common block elements with newlines
    html = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    html = re.sub(r"</(p|div|tr|li|h[1-6])>", "\n", html, flags=re.IGNORECASE)

    # Remove all remaining tags
    html = re.sub(r"<[^>]+>", "", html)

    # Unescape HTML entities
    text = unescape(html)

    # Normalize whitespace
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n", "\n\n", text)

    return text.strip()


def parse_email_address(address: str) -> tuple[str, str]:
    """Parse email address into name and email parts.

    Args:
        address: Email address string (e.g., "Name <email@example.com>").

    Returns:
        Tuple of (name, email).
    """
    match = re.match(r'^"?([^"<]*)"?\s*<?([^>]+)>?$', address.strip())
    if match:
        name = match.group(1).strip().strip('"')
        email = match.group(2).strip()
        return name, email
    return "", address.strip()


def get_header_value(headers: list[dict], name: str) -> str:
    """Get a header value by name.

    Args:
        headers: List of header dicts with 'name' and 'value'.
        name: Header name to find (case-insensitive).

    Returns:
        Header value or empty string.
    """
    name_lower = name.lower()
    for header in headers:
        if header.get("name", "").lower() == name_lower:
            return header.get("value", "")
    return ""


def parse_date(date_str: str) -> datetime:
    """Parse email date string to datetime.

    Args:
        date_str: Date string from email header.

    Returns:
        Parsed datetime (UTC).
    """
    try:
        return parsedate_to_datetime(date_str)
    except Exception:
        # Fallback: try common formats
        formats = [
            "%a, %d %b %Y %H:%M:%S %z",
            "%d %b %Y %H:%M:%S %z",
            "%Y-%m-%d %H:%M:%S",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        # Last resort: return current time
        return datetime.now()


def extract_body_from_parts(parts: list[dict]) -> tuple[str, str]:
    """Extract text and HTML body from message parts.

    Args:
        parts: List of message part dicts.

    Returns:
        Tuple of (text_body, html_body).
    """
    text_body = ""
    html_body = ""

    for part in parts:
        mime_type = part.get("mimeType", "")
        body = part.get("body", {})
        data = body.get("data", "")

        if mime_type == "text/plain" and data:
            text_body = decode_base64(data)
        elif mime_type == "text/html" and data:
            html_body = decode_base64(data)
        elif mime_type.startswith("multipart/"):
            # Recursively process nested parts
            nested_parts = part.get("parts", [])
            nested_text, nested_html = extract_body_from_parts(nested_parts)
            if nested_text:
                text_body = nested_text
            if nested_html:
                html_body = nested_html

    return text_body, html_body


def extract_attachments(parts: list[dict]) -> list[Attachment]:
    """Extract attachment metadata from message parts.

    Args:
        parts: List of message part dicts.

    Returns:
        List of Attachment objects.
    """
    attachments = []

    for part in parts:
        filename = part.get("filename", "")
        body = part.get("body", {})
        attachment_id = body.get("attachmentId")

        if filename and attachment_id:
            attachments.append(
                Attachment(
                    attachment_id=attachment_id,
                    filename=filename,
                    mime_type=part.get("mimeType", "application/octet-stream"),
                    size=body.get("size", 0),
                )
            )
        elif part.get("mimeType", "").startswith("multipart/"):
            # Recursively process nested parts
            nested = extract_attachments(part.get("parts", []))
            attachments.extend(nested)

    return attachments


def parse_gmail_message(message: dict, account_name: str = "") -> EmailData:
    """Parse a Gmail API message into EmailData.

    Args:
        message: Gmail API message dict (full format).
        account_name: Name of the account this came from.

    Returns:
        Parsed EmailData object.
    """
    logger = get_logger()

    message_id = message.get("id", "")
    thread_id = message.get("threadId", "")

    payload = message.get("payload", {})
    headers = payload.get("headers", [])

    # Extract headers
    subject = get_header_value(headers, "Subject")
    from_header = get_header_value(headers, "From")
    date_str = get_header_value(headers, "Date")

    sender_name, sender = parse_email_address(from_header)
    email_date = parse_date(date_str)

    # Extract labels
    labels = message.get("labelIds", [])

    # Extract body
    text_body = ""
    html_body = ""

    # Check if body is directly in payload
    body = payload.get("body", {})
    body_data = body.get("data", "")

    if body_data:
        mime_type = payload.get("mimeType", "")
        if mime_type == "text/plain":
            text_body = decode_base64(body_data)
        elif mime_type == "text/html":
            html_body = decode_base64(body_data)
    else:
        # Body is in parts
        parts = payload.get("parts", [])
        text_body, html_body = extract_body_from_parts(parts)

    # If no text body, derive from HTML
    if not text_body and html_body:
        text_body = strip_html(html_body)

    # Extract attachments
    parts = payload.get("parts", [])
    attachments = extract_attachments(parts)

    return EmailData(
        message_id=message_id,
        thread_id=thread_id,
        sender=sender,
        sender_name=sender_name,
        subject=subject,
        date=email_date,
        body_text=text_body,
        body_html=html_body,
        attachments=attachments,
        labels=labels,
        account_name=account_name,
    )
