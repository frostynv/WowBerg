"""Look up realms and their connected-realm identifiers."""

from wowberg.blizzard_oath_client import BlizzardOAuthClient, BlizzardRegions
from wowberg.logger import LogService
from wowberg.services.blizzard_api import BlizzardAPIError, BlizzardAPIInterface, BlizzardUtils

import requests


class RealmDataService(BlizzardAPIInterface):
    """Look up World of Warcraft realm data from the Blizzard API.

    Contract:
    - Use the supplied OAuth client for realm and connected-realm requests.

    Methods:
    - __init__(self, client): initialize the service with an OAuth client.
    - get_connect_realm_id(self, region, realm_name): retrieve a connected-realm ID.
    """

    def __init__(self, client: BlizzardOAuthClient):
        """Initialize the RealmDataService with a Blizzard OAuth client.

        Args:
            client (BlizzardOAuthClient): Authenticated client for Blizzard API requests.
        """
        super().__init__(client=client)

    def get_connect_realm_id(
        self,
        region: BlizzardRegions = BlizzardRegions.US,  # default to US region TODO: remove in release
        realm_name: str = "ursin",  # default to Ursin realm TODO: remove in release
    ) -> str | None:
        """Fetch realm data and return the connected-realm ID.

        Args:
            region: Blizzard region containing the realm.
            realm_name: Realm slug used in the realm API request.

        Returns:
            str | None: Connected-realm ID as a string, or None after a caught
                request error or when the response has no ID.

        Raises:
            BlizzardAPIError: If the returned ID is not a string or integer.
        """
        request_url = f"{BlizzardUtils.url(region=region)}/realm/{realm_name}"
        request_headers = BlizzardUtils.get_header_signature(
            token=self.client.get_token(),
            namespace="dynamic",
            region=region,
        )
        request_params = {
            "locale": "en_US",
        }

        try:
            response = requests.get(
                request_url,
                headers=request_headers,
                params=request_params,
                timeout=20,
            )
        except Exception as e:
            LogService.log(
                f"Error occurred while making realm API request: {e}",
                prefix="[ERR]",
            )
            return None

        try:
            response = requests.get(
                response.json()["connected_realm"]["href"],
                headers=request_headers,
                timeout=20,
            )
        except Exception as e:
            LogService.log(
                f"Error occurred while making connected realm API request: {e}",
                prefix="[ERR]",
            )
            return None

        realm_id = response.json().get("id")
        if realm_id is None:
            return None
        if isinstance(realm_id, bool) or not isinstance(realm_id, (str, int)) or realm_id == "":
            raise BlizzardAPIError("BLIZZARD_INVALID_CONNECTED_REALM_ID")
        return str(realm_id)
