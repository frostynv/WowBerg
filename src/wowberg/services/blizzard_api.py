"""Shared Blizzard API contracts, errors, and request construction."""

from abc import ABC
from typing import Optional

from wowberg.blizzard_oath_client import BlizzardRegions, BlizzardOAuthClient
from wowberg.logger import LogService

class BlizzardNamespaces:
    """Names of Blizzard API data namespaces.

    Contract:
    - Constants are combined with a region when building request headers.

    Methods:
    - No public methods; use the namespace constants.
    """
    PROFILE = "profile"
    STATIC = "static"
    DYNAMIC = "dynamic"


class BlizzardAPIError(RuntimeError):
    """Represent an unexpected Blizzard API service failure.

    Contract:
    - Store the message, optional description, and logging level.

    Methods:
    - __init__(self, message, description, error_level): initialize error details.
    """

    MESSAGE = "Unexpected error occured in Blizzard API Service."

    def __init__(
        self,
        message: Optional[str] = MESSAGE,
        description: Optional[str] = None,
        error_level: LogService.LoggingLevels = LogService.LoggingLevels.CRITICAL,
    ):
        """Initialize API error details.

        Args:
            message: Error message.
            description: Additional error information.
            error_level: Suggested logging level.
        """
        super().__init__(message)
        self.error_level = error_level
        self.message = message
        self.description = description


class BlizzardInvalidRegionException(BlizzardAPIError):
    """Represent an invalid Blizzard API region.

    Contract:
    - Specialize BlizzardAPIError with a region-specific default message.

    Methods:
    - __init__(self, message, description, error_level): initialize error details.
    """

    MESSAGE = "Invalid Blizzard API region"

    def __init__(
        self,
        message: Optional[str] = MESSAGE,
        description: Optional[str] = None,
        error_level: LogService.LoggingLevels = LogService.LoggingLevels.CRITICAL,
    ):
        """Initialize invalid-region error details.

        Args:
            message: Error message.
            description: Additional error information.
            error_level: Suggested logging level.
        """
        super().__init__(message, description, error_level)


class BlizzardMethodNotAllowedError(BlizzardAPIError):
    """Represent a disallowed Blizzard API request method.

    Contract:
    - Specialize BlizzardAPIError with a method-specific default message.

    Methods:
    - __init__(self, message, description, error_level): initialize error details.
    """

    MESSAGE = "Invalid HTTP method used for Blizzard API endpoint"

    def __init__(
        self,
        message: Optional[str] = MESSAGE,
        description: Optional[str] = None,
        error_level: LogService.LoggingLevels = LogService.LoggingLevels.CRITICAL,
    ):
        """Initialize method-not-allowed error details.

        Args:
            message: Error message.
            description: Additional error information.
            error_level: Suggested logging level.
        """
        super().__init__(message, description, error_level)


class BlizzardAPIInterface(ABC):
    """Provide shared client and data access for Blizzard API services.

    Contract:
    - Construct with a Blizzard OAuth client.
    - Subclasses populate the cached data exposed by the data property.

    Methods:
    - __init__(self, client): store the client and initialize cached data.
    - client(self): return the configured OAuth client.
    - data(self): return cached data.
    - is_connected(self): check the client token's validity.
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
    """Build common Blizzard API URLs and authorization headers.

    Responsibility:
    - Format regional hosts and namespace values for API requests.

    Methods:
    - get_header_signature(token, namespace, region): build request headers.
    - get_region_namespace(type, region): combine a namespace and region.
    - url(region): return the regional WoW game-data base URL.
    """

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

        Returns:
            str: Namespace combined with the region.
        """
        
        return f"{type}-{region}"
    
    
    @staticmethod
    def url(region: BlizzardRegions) -> str:
        """Return the WoW game-data base URL for a region.

        Args:
            region: Blizzard region used to construct the API host.

        Returns:
            str: Regional WoW game-data base URL without a trailing slash.
        """
        return f"https://{region}.api.blizzard.com/data/wow"
        
        

__all__ = ["BlizzardAPIInterface", "BlizzardNamespaces", "BlizzardAPIError", "BlizzardInvalidRegionException", "BlizzardMethodNotAllowedError"]
