"""Blizzard API OAuth2 client for authenticated regional requests.

This module provides a small retrieval client for the Battle.net
client-credentials flow and regional Blizzard REST endpoints.

Usage:
    from wowberg.blizzard_oath_client import BlizzardOAuthClient, BlizzardRegions

    client = BlizzardOAuthClient(client_id, client_secret, region=BlizzardRegions.US)
    token = client.get_token()

The client validates cached tokens and fetches a replacement when needed.
"""

from __future__ import annotations
import os
from enum import StrEnum
from typing import Optional, Any

# HTTP client for authenticated Blizzard API requests.
import requests
from authlib.integrations.requests_client import OAuth2Session
# Load local credentials from an ignored environment file.
from dotenv import load_dotenv

from wowberg.logger import LogService


class BlizzardRegions(StrEnum):
    """Region identifiers used to build Blizzard API hosts and namespaces.

    Contract:
    - Members are string values suitable for URL and namespace formatting.

    Methods:
    - No public methods; use the enum members as region identifiers.
    """
    US = "us"
    EU = "eu"
    KR = "kr"
    TW = "tw"


class BlizzardAuthError(RuntimeError):
    """Represent a failure while authenticating with Blizzard.

    Contract:
    - Carries a user-facing message, optional description, and logging level.

    Methods:
    - __init__(self, message, description, error_level): initialize error details.
    """

    MESSAGE = "General authentication error with Blizzard API"

    def __init__(
        self,
        message: Optional[str] = MESSAGE,
        description: Optional[str] = None,
        error_level: LogService.LoggingLevels = LogService.LoggingLevels.CRITICAL,
    ):
        """Initialize authentication error details.

        Args:
            message: Error message.
            description: Additional error information.
            error_level: Suggested logging level.
        """
        super().__init__(message)
        self.error_level = error_level
        self.message = message
        self.description = description


class BlizzardInvalidTokenException(BlizzardAuthError):
    """Represent an invalid or expired Blizzard access token.

    Contract:
    - Specializes BlizzardAuthError with a warning-level default.

    Methods:
    - __init__(self, message, description, error_level): initialize token error details.
    """

    MESSAGE = "Authentication failed with token provided to Blizzard API"

    def __init__(
        self,
        message: Optional[str] = MESSAGE,
        description: Optional[str] = None,
        error_level: LogService.LoggingLevels = LogService.LoggingLevels.WARN,
    ):
        """Initialize invalid-token error details.

        Args:
            message: Error message.
            description: Additional error information.
            error_level: Suggested logging level.
        """
        self.error_level = error_level
        super().__init__(message, description, error_level)


class BlizzardOAuthClient:
    """Authenticate requests to Blizzard's OAuth service.

    Contract:
    - Use supplied credentials or BLIZZARD_CLIENT_ID and BLIZZARD_CLIENT_SECRET.
    - Retrieve a valid access token with get_token().

    Methods:
    - __init__(self, client_id, client_secret, region): store credentials and region.
    - authenticate(self): request and cache a client-credentials access token.
    - get_token(self): return a valid token, authenticating when necessary.
    - is_connected(self): check token validity with Blizzard.
    """

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        region: BlizzardRegions = BlizzardRegions.US,
    ):
        """Initialize the Blizzard API client.

        Args:
            client_id: Blizzard application client ID. Defaults to the environment.
            client_secret: Blizzard application client secret. Defaults to the environment.
            region (BlizzardRegions): Blizzard API region, such as ``us`` or ``eu``.

        Raises:
            BlizzardAuthError: If either credential is missing or empty.
        """
        if client_id is None or client_secret is None:
            load_dotenv()
        client_id = client_id if client_id is not None else os.getenv("BLIZZARD_CLIENT_ID", "")
        client_secret = (
            client_secret if client_secret is not None else os.getenv("BLIZZARD_CLIENT_SECRET", "")
        )
        if not client_id.strip() or not client_secret.strip():
            raise BlizzardAuthError(
                "BLIZZARD_CREDENTIALS_MISSING: Set BLIZZARD_CLIENT_ID and "
                "BLIZZARD_CLIENT_SECRET."
            )
        self._token_dict: dict[str, Any] = {}
        self._client_id = client_id
        self._client_secret = client_secret
        self._region = region

    def authenticate(self) -> dict[str, Any]:
        """Fetch and cache a client-credentials token, logging success.

        Returns:
            dict[str, Any]: OAuth token dict with 'access_token' key.

        Raises:
            BlizzardAuthError: If the token request fails.
        """
        if not self._region:
            raise BlizzardAuthError("BLIZZARD_INVALID_REGION")

        url = f"https://{self._region}.oauth.battle.net/token"
        try:
            oauth = OAuth2Session(
                client_id=self._client_id, client_secret=self._client_secret
            )
            self._token_dict = oauth.fetch_token(url=url, grant_type="client_credentials")
        except Exception as e:  # keep broad to wrap external library errors
            raise BlizzardAuthError(description=f"HTTP request failed: {e}")

        LogService.log(
            f"Successfully authenticated with Blizzard OAuth ({self._region}).",
            prefix=LogService.LoggingLevels.INFO,
            handler="blizzard",
        )
        return self._token_dict

    def get_token(self) -> str:
        """Return a valid access token, refreshing it when needed.

        Returns:
            str: Access token for Blizzard API requests.

        Raises:
            BlizzardAuthError: If token validation or authentication fails.
        """
        if self.is_connected():
            # Unchecked access to the 'access_token' key, but we know it exists if the token is valid.
            return self._token_dict["access_token"]

        # If the token is not valid or missing, attempt to authenticate and fetch a new token.
        self.authenticate()
        
        return self._token_dict["access_token"]

    def is_connected(self) -> bool:
        """Check if the client has a valid token.

        Returns:
            bool: True if Blizzard validates the token; False if missing or invalid.

        Raises:
            BlizzardAuthError: If token validation fails unexpectedly.
        """
        access_token = self._token_dict.get("access_token")
        if not access_token:
            return False

        try:
            # Blizzard recommends sending the token in the POST body rather than the URL.
            response = requests.post(
                "https://oauth.battle.net/check_token",
                data={"token": access_token},
                timeout=5,
            )
        except Exception as e:
            # raise all exceptions as BlizzardAuthError to unify error handling for callers
            raise BlizzardAuthError(description=f"HTTP request failed: {e}")

        # case: 405: Method Not Allowed (bad api usage)
        if response.status_code == 405:
            raise BlizzardAuthError(
                description=f"Invalid HTTP method used for Blizzard API endpoint: {response}"
            )
        # case: 400: Bad Request (invalid token, could be expired or malformed)
        elif response.status_code == 400:
            if response.json().get("error") == "invalid_token":
                return False
            else:
                raise BlizzardAuthError(
                    description=f"Unexpected error response returning same status code as invalid token: {response}"
                )
        # case: 200 OK (valid token)
        elif response.status_code == 200:
            return True
        else:
            raise BlizzardAuthError(
                description=f"Unexpected response from Blizzard when checking token validity: {response}",
            )


__all__ = [
    "BlizzardOAuthClient",
    "BlizzardInvalidTokenException",
    "BlizzardAuthError",
    "BlizzardRegions",
]
