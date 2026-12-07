from abc import ABC
from typing import Optional

from wowberg.blizzard_oath_client import BlizzardRegions, BlizzardOAuthClient
from wowberg.logger import LogService

class BlizzardNamespaces:
    """Constants for Blizzard API namespaces."""
    PROFILE = "profile"
    STATIC = "static"
    DYNAMIC = "dynamic"


class BlizzardAPIError(RuntimeError):
    """Domain unexpected error for Blizzard API service failures."""

    MESSAGE = "Unexpected error occured in Blizzard API Service."

    def __init__(
        self,
        message: Optional[str] = MESSAGE,
        description: Optional[str] = None,
        error_level: LogService.LoggingLevels = LogService.LoggingLevels.CRITICAL,
    ):
        super().__init__(message)
        self.error_level = error_level
        self.message = message
        self.description = description


class BlizzardInvalidRegionException(BlizzardAPIError):
    """Domain error for invalid Blizzard API region."""

    MESSAGE = "Invalid Blizzard API region"

    def __init__(
        self,
        message: Optional[str] = MESSAGE,
        description: Optional[str] = None,
        error_level: LogService.LoggingLevels = LogService.LoggingLevels.CRITICAL,
    ):
        super().__init__(message, description, error_level)


class BlizzardMethodNotAllowedError(BlizzardAPIError):
    """Domain error for invalid HTTP method usage with Blizzard API."""

    MESSAGE = "Invalid HTTP method used for Blizzard API endpoint"

    def __init__(
        self,
        message: Optional[str] = MESSAGE,
        description: Optional[str] = None,
        error_level: LogService.LoggingLevels = LogService.LoggingLevels.CRITICAL,
    ):
        super().__init__(message, description, error_level)


class BlizzardAPIInterface(ABC):
    """
    BlizzardAPIInterface defines the interface for a Blizzard API data provider.
    Functionalities:
    - Modular design to allow for different implementation of different type of data, such as price data, item information data, etc.
    - Fetching data for a given symbol.
    - Encapsulate error handling, data formatting, and configuration management related to specific data sources.
    """

    def __init__(self, client: BlizzardOAuthClient):
        """Initialize the Blizzard API interface.
        
        Args:
            client (BlizzardOAuthClient): Authenticated client for Blizzard API requests.
        """
        super().__init__()
        self._client = client
        self._data: dict[str, object] = {}
    
    @property
    def client(self) -> BlizzardOAuthClient:
        """Return the Blizzard OAuth client.
        
        Returns:
            BlizzardOAuthClient: The authenticated client for API requests.
            
        Raises:
            RuntimeError: If the client is None.
        """
        client: BlizzardOAuthClient | None = self._client
        if client is None:
            raise RuntimeError(
                "BlizzardAPIInterface requires a BlizzardOAuthClient"
            )
        return client
    
    @property
    def data(self) -> dict[str, object]:
        """Return the cached data fetched from the Blizzard API.
        
        Returns:
            dict[str, object]: The cached data.
        """
        return self._data
        
    def is_connected(self) -> bool:
        """
        Check if the data provider is connected to the data sources.

        Returns:
            bool: True if connected, False otherwise.
        """
        client: BlizzardOAuthClient | None = self._client
        # null check
        if client is None:
            return False
        return client.is_connected()
    
class BlizzardUtils:
    @staticmethod
    def get_header_signature(token: str, namespace: str, region: BlizzardRegions) -> dict[str, str]:
        """
        Get the headers for the API request with OAuth authentication.

        Args:
            token (str): The OAuth access token string (extracted from the 'access_token' key 
                of the OAuth2 response dict, not the full dict response).
            namespace (str): The API namespace to use (e.g., "profile", "static", "dynamic").
            region (BlizzardRegions): The Blizzard region for the request.

        Returns:
            dict[str, str]: A dictionary containing the headers for the API request.
        """
        header = {
            "Authorization": f"Bearer {token}",
            "Battlenet-Namespace": f"{BlizzardUtils.get_region_namespace(namespace, region)}"
        }
        return header

    @staticmethod  
    def get_region_namespace(type: str, region: BlizzardRegions) -> str:
        """
        Get the appropriate namespace for the API based on the region.

        Args:
            type (str): The type of namespace (e.g., "profile", "static", "dynamic").
            region (BlizzardRegions): The Blizzard region for which to determine the namespace.
        """
        
        return f"{type}-{region}"
    
    
    @staticmethod
    def url(region: BlizzardRegions) -> str:
        """Return the realm endpoint URL for the provided region and realm id."""
        return f"https://{region}.api.blizzard.com/data/wow"
        
        

__all__ = ["BlizzardAPIInterface", "BlizzardNamespaces", "BlizzardAPIError", "BlizzardInvalidRegionException", "BlizzardMethodNotAllowedError"]
