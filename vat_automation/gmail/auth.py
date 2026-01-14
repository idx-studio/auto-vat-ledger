"""Gmail OAuth 2.0 authentication handler."""

import os
from pathlib import Path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build, Resource

from vat_automation.utils.logger import get_logger

# Gmail API scope - read-only access
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


class GmailAuthError(Exception):
    """Exception raised for Gmail authentication errors."""

    pass


class GmailAuth:
    """Handles Gmail OAuth 2.0 authentication for multiple accounts.

    Attributes:
        credentials_dir: Directory containing OAuth credentials and tokens.
        credentials_file: Path to the OAuth client credentials JSON file.
    """

    def __init__(self, credentials_dir: Path | str):
        """Initialize GmailAuth.

        Args:
            credentials_dir: Directory containing credentials.json and token files.
        """
        self.credentials_dir = Path(credentials_dir).expanduser()
        self.credentials_file = self.credentials_dir / "credentials.json"
        self.logger = get_logger()

    def _get_token_path(self, token_file: str) -> Path:
        """Get full path for a token file.

        Args:
            token_file: Token filename (e.g., 'token_account1.json').

        Returns:
            Full path to the token file.
        """
        return self.credentials_dir / token_file

    def _load_credentials(self, token_file: str) -> Optional[Credentials]:
        """Load existing credentials from token file.

        Args:
            token_file: Token filename.

        Returns:
            Credentials if valid token exists, None otherwise.
        """
        token_path = self._get_token_path(token_file)

        if not token_path.exists():
            return None

        try:
            creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
            return creds
        except Exception as e:
            self.logger.warning(f"Failed to load credentials from {token_path}: {e}")
            return None

    def _save_credentials(self, creds: Credentials, token_file: str) -> None:
        """Save credentials to token file.

        Args:
            creds: Credentials to save.
            token_file: Token filename.
        """
        token_path = self._get_token_path(token_file)

        # Ensure directory exists
        token_path.parent.mkdir(parents=True, exist_ok=True)

        with open(token_path, "w") as f:
            f.write(creds.to_json())

        self.logger.debug(f"Saved credentials to {token_path}")

    def _refresh_credentials(self, creds: Credentials) -> Credentials:
        """Refresh expired credentials.

        Args:
            creds: Credentials to refresh.

        Returns:
            Refreshed credentials.

        Raises:
            GmailAuthError: If refresh fails.
        """
        try:
            creds.refresh(Request())
            return creds
        except Exception as e:
            raise GmailAuthError(f"Failed to refresh credentials: {e}")

    def _run_oauth_flow(self) -> Credentials:
        """Run the OAuth 2.0 authorization flow.

        Opens a browser for user to authenticate.

        Returns:
            New credentials from OAuth flow.

        Raises:
            GmailAuthError: If OAuth flow fails.
        """
        if not self.credentials_file.exists():
            raise GmailAuthError(
                f"credentials.json not found at {self.credentials_file}. "
                "Please download OAuth credentials from Google Cloud Console."
            )

        try:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(self.credentials_file), SCOPES
            )
            creds = flow.run_local_server(port=0)
            return creds
        except Exception as e:
            raise GmailAuthError(f"OAuth flow failed: {e}")

    def authenticate(self, token_file: str, force_new: bool = False) -> Credentials:
        """Authenticate and return valid credentials.

        Args:
            token_file: Token filename for this account.
            force_new: If True, force new authentication even if token exists.

        Returns:
            Valid credentials.

        Raises:
            GmailAuthError: If authentication fails.
        """
        creds = None

        if not force_new:
            creds = self._load_credentials(token_file)

        if creds and creds.valid:
            self.logger.debug(f"Using existing valid credentials from {token_file}")
            return creds

        if creds and creds.expired and creds.refresh_token:
            self.logger.info(f"Refreshing expired credentials for {token_file}")
            try:
                creds = self._refresh_credentials(creds)
                self._save_credentials(creds, token_file)
                return creds
            except GmailAuthError:
                self.logger.warning("Refresh failed, initiating new OAuth flow")

        # Need new authentication
        self.logger.info(f"Starting OAuth flow for {token_file}")
        creds = self._run_oauth_flow()
        self._save_credentials(creds, token_file)
        return creds

    def get_gmail_service(self, token_file: str) -> Resource:
        """Get an authenticated Gmail API service.

        Args:
            token_file: Token filename for this account.

        Returns:
            Gmail API service resource.

        Raises:
            GmailAuthError: If authentication fails.
        """
        creds = self.authenticate(token_file)
        return build("gmail", "v1", credentials=creds)

    def test_connection(self, token_file: str) -> dict:
        """Test connection to Gmail API.

        Args:
            token_file: Token filename for this account.

        Returns:
            Dict with connection status and email address.

        Raises:
            GmailAuthError: If connection test fails.
        """
        try:
            service = self.get_gmail_service(token_file)
            profile = service.users().getProfile(userId="me").execute()
            return {
                "success": True,
                "email": profile.get("emailAddress"),
                "messages_total": profile.get("messagesTotal"),
            }
        except Exception as e:
            raise GmailAuthError(f"Connection test failed: {e}")

    def is_authenticated(self, token_file: str) -> bool:
        """Check if account has valid authentication.

        Args:
            token_file: Token filename for this account.

        Returns:
            True if valid credentials exist.
        """
        creds = self._load_credentials(token_file)
        if not creds:
            return False

        if creds.valid:
            return True

        if creds.expired and creds.refresh_token:
            try:
                self._refresh_credentials(creds)
                return True
            except GmailAuthError:
                return False

        return False

    def revoke(self, token_file: str) -> bool:
        """Revoke and delete credentials for an account.

        Args:
            token_file: Token filename for this account.

        Returns:
            True if successfully revoked/deleted.
        """
        token_path = self._get_token_path(token_file)

        if token_path.exists():
            token_path.unlink()
            self.logger.info(f"Deleted token file: {token_path}")
            return True

        return False
