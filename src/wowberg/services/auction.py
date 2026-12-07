"""Retrieve and cache auction-house data from Blizzard's World of Warcraft API."""

# Parse Blizzard's HTTP date header for the auction cache timestamp.
from email.utils import parsedate_to_datetime

import requests

from wowberg.blizzard_oath_client import (
    BlizzardInvalidTokenException,
    BlizzardOAuthClient,
    BlizzardRegions,
)
from wowberg.logger import LogService
from wowberg.services.blizzard_api import (
    BlizzardAPIError,
    BlizzardAPIInterface,
    BlizzardMethodNotAllowedError,
    BlizzardUtils,
)
from wowberg.services.realm import RealmDataService


class AuctionDataService(BlizzardAPIInterface):
    """Fetch auction-house data and retain its conditional-request metadata.

    Contract:
    - Construct with an authenticated BlizzardOAuthClient.
    - Store the latest auction payload and Blizzard Last-Modified header in memory.

    Methods:
    - __init__(self, client): initialize the client and empty auction cache.
    - is_modified(self, region, realm_name): check whether cached auction data is stale.
    - data_region(self): return the region associated with the cached payload.
    - data_realm(self): return the realm associated with the cached payload.
    - data_last_modified(self): return the cached timestamp in filename-safe form.
    - update_all_auctions(self, region, realm_name, cached): fetch auction data or reuse cache.
    """

    def __init__(self, client: BlizzardOAuthClient):
        self._region: BlizzardRegions | None = None
        self._realm: str | None = None
        # Raw HTTP Last-Modified header from Blizzard, echoed back as If-Modified-Since.
        self._last_modified: str | None = None
        super().__init__(client=client)

    def _has_cached(self, region: BlizzardRegions, realm_name: str) -> bool:
        """Return True when stored data belongs to the given region and realm."""
        return (
            self._last_modified is not None
            and self._region == region
            and self._realm == realm_name
        )

    def is_modified(
        self,
        region: BlizzardRegions = BlizzardRegions.US,
        realm_name: str = "ursin",
    ) -> bool:
        """Check if the auction data has been modified since the last fetch."""
        last_modified = self._last_modified
        if last_modified is None or not self._has_cached(region, realm_name):
            return True

        connected_realm_id = RealmDataService(
            client=self.client
        ).get_connect_realm_id(
            region=region,
            realm_name=realm_name,
        )

        request_url = f"{BlizzardUtils.url(region=region)}/connected-realm/{connected_realm_id}/auctions"
        request_headers = BlizzardUtils.get_header_signature(
            token=self.client.get_token(),
            namespace="dynamic",
            region=region,
        )
        request_headers["If-Modified-Since"] = last_modified

        # stream=True so only headers are read; the full payload can exceed 10 MB.
        with requests.get(
            request_url, headers=request_headers, timeout=20, stream=True
        ) as response:
            return response.status_code != 304

    @property
    def data_region(self) -> BlizzardRegions | None:
        """Return the region associated with the currently stored auction data."""
        return self._region

    @property
    def data_realm(self) -> str | None:
        """Return the realm name associated with the currently stored auction data."""
        return self._realm

    @property
    def data_last_modified(self) -> str | None:
        """Return the Last-Modified time of the stored auction data as a filename-safe string."""
        if self._last_modified:
            return parsedate_to_datetime(self._last_modified).strftime("%Y-%m-%dT%H-%M-%S")
        return None

    def update_all_auctions(
        self,
        region: BlizzardRegions = BlizzardRegions.US,
        realm_name: str = "ursin",
        cached: bool = False,
    ) -> bool:
        """Fetch or update auction data for the specified region and realm.

        Returns:
            bool: True if new data was stored, False if unchanged or the request failed.
        """
        connected_realm_id = RealmDataService(
            client=self.client
        ).get_connect_realm_id(
            region=region,
            realm_name=realm_name,
        )

        request_param = {
            "locale": "en_US",
        }
        request_url = f"{BlizzardUtils.url(region=region)}/connected-realm/{connected_realm_id}/auctions"
        request_headers = (
            BlizzardUtils.get_header_signature(
                token=self.client.get_token(),
                namespace="dynamic",
                region=region,
            )
        )

        last_modified = self._last_modified
        if cached and last_modified is not None and self._has_cached(region, realm_name):
            request_headers["If-Modified-Since"] = last_modified

        try:
            response = requests.get(
                url=request_url,
                headers=request_headers,
                params=request_param,
                timeout=20,
            )
        except Exception as e:
            LogService.log(
                f"Error while fetching auction data: {e}",
                prefix=LogService.LoggingLevels.CRITICAL,
                handler="blizzard",
            )
            return False

        # 405: Method Not Allowed (bad api usage)
        if response.status_code == 405:
            raise BlizzardMethodNotAllowedError(
                f"BLIZZARD_METHOD_NOT_ALLOWED {response}"
            )
        # 400: Bad Request (invalid token, could be expired or malformed)
        elif response.status_code == 400:
            raise BlizzardInvalidTokenException(
                f"BLIZZARD_TOKEN_CHECK_BAD_REQUEST {response}"
            )

        elif response.status_code == 304:
            LogService.log(
                f"BLIZZARD_AUCTIONS_NOT_MODIFIED {realm_name} ({region}).",
                prefix=LogService.LoggingLevels.INFO,
                handler="blizzard",
            )
            return False
        # 200: OK (valid token)
        elif response.status_code == 200:
            self._data = response.json()
            self._region = region
            self._realm = realm_name
            self._last_modified = response.headers.get("Last-Modified")
            return True
        else:
            LogService.log(
                f"BLIZZARD_UNKNOWN_RESPONSE: {response}",
                prefix=LogService.LoggingLevels.WARN,
                handler="blizzard",
            )
            raise BlizzardAPIError(f"BLIZZARD_UNKNOWN_RESPONSE: {response}")
