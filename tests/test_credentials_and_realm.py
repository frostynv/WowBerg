"""Verify Blizzard credential configuration and connected-realm IDs."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from dotenv import load_dotenv

from wowberg.blizzard_oath_client import BlizzardAuthError, BlizzardOAuthClient
from wowberg.services.blizzard_api import BlizzardAPIError
from wowberg.services.realm import RealmDataService


class CredentialTests(unittest.TestCase):
    """Verify credentials are resolved without bundled defaults.

    Responsibility:
    - Check explicit, environment-file, and missing credential cases.

    Methods:
    - test_explicit_credentials: preserve injected credentials.
    - test_environment_file: load credentials while respecting environment overrides.
    - test_missing_credentials: reject absent or blank credentials.
    """

    def test_explicit_credentials(self):
        """Use explicitly supplied credentials without loading an environment file."""
        with patch("wowberg.blizzard_oath_client.load_dotenv") as load:
            client = BlizzardOAuthClient("client", "secret")
        self.assertEqual((client._client_id, client._client_secret), ("client", "secret"))
        load.assert_not_called()

    def test_environment_file(self):
        """Load a local file without overriding existing environment values."""
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text(
                "BLIZZARD_CLIENT_ID=file-id\nBLIZZARD_CLIENT_SECRET=file-secret\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"BLIZZARD_CLIENT_ID": "environment-id"}, clear=True):
                with patch(
                    "wowberg.blizzard_oath_client.load_dotenv",
                    side_effect=lambda: load_dotenv(dotenv_path=env_file),
                ):
                    client = BlizzardOAuthClient()
        self.assertEqual(
            (client._client_id, client._client_secret), ("environment-id", "file-secret")
        )

    def test_missing_credentials(self):
        """Reject missing or blank credentials with an actionable error."""
        with patch.dict(os.environ, {}, clear=True), patch(
            "wowberg.blizzard_oath_client.load_dotenv"
        ):
            for client_id, secret in ((None, None), ("client", ""), (" ", "secret")):
                with self.subTest(client_id=client_id, secret=secret):
                    with self.assertRaisesRegex(BlizzardAuthError, "BLIZZARD_CLIENT_ID"):
                        BlizzardOAuthClient(client_id, secret)


class RealmIdTests(unittest.TestCase):
    """Verify connected-realm IDs are represented as strings.

    Responsibility:
    - Check valid, absent, and invalid ID values from Blizzard responses.

    Methods:
    - test_realm_id: normalize integers and preserve strings or absent IDs.
    - test_invalid_realm_id: reject invalid ID types.
    """

    def setUp(self):
        """Prepare a service with a mocked OAuth client."""
        client = MagicMock(spec=BlizzardOAuthClient)
        client.get_token.return_value = "token"
        self.service = RealmDataService(client)

    def test_realm_id(self):
        """Convert numeric IDs to strings and preserve missing IDs."""
        for value, expected in ((123, "123"), ("123", "123"), (0, "0"), (None, None)):
            with self.subTest(value=value):
                realm_response = MagicMock()
                realm_response.json.return_value = {"connected_realm": {"href": "https://example.test"}}
                connected_response = MagicMock()
                connected_response.json.return_value = {"id": value}
                with patch(
                    "wowberg.services.realm.requests.get",
                    side_effect=[realm_response, connected_response],
                ):
                    result = self.service.get_connect_realm_id()
                self.assertEqual(result, expected)

    def test_invalid_realm_id(self):
        """Reject invalid JSON ID types instead of stringifying them."""
        for value in (True, {}, ""):
            with self.subTest(value=value):
                realm_response = MagicMock()
                realm_response.json.return_value = {"connected_realm": {"href": "https://example.test"}}
                connected_response = MagicMock()
                connected_response.json.return_value = {"id": value}
                with patch(
                    "wowberg.services.realm.requests.get",
                    side_effect=[realm_response, connected_response],
                ):
                    with self.assertRaises(BlizzardAPIError):
                        self.service.get_connect_realm_id()


if __name__ == "__main__":
    unittest.main()
