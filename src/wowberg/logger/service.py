"""Logger encapsulation using Python's logging module.

Supports external configuration for stream handling and multi-purpose logging.
Configuration uses an explicit path, LOG_CONFIG_PATH, or a module-relative path.
"""

from __future__ import annotations

from enum import Enum
import logging
import logging.config
import os
from pathlib import Path
from typing import ClassVar, Optional
import yaml


class LogService:
    """Forward messages to configured Python loggers.

    Responsibility:
    - Initialize logging once and select named loggers and levels for messages.

    Methods:
    - __init__(self, config_path): initialize the singleton logging configuration.
    - log(cls, message, prefix, handler, args): log through a selected named logger.
    - debug(self, message): log a debug message through the root application logger.
    - info(self, message): log an informational message.
    - warning(self, message): log a warning message.
    - critical(self, message): log a critical message.
    """

    _instance: ClassVar[LogService | None] = None
    _app_name: str = os.getenv("APP_CODE", "wowberg")
    
    class LoggingLevels(str,Enum):
        """Names mapped to Python logging levels.

        Contract:
        - Members supply supported level names to LogService.log().

        Methods:
        - No public methods; use the enum members as level names.
        """
        TEST = "DEBUG"
        INFO = "INFO"
        WARN = "WARNING"
        CRITICAL = "CRITICAL"

    def __new__(cls):
        """Ensure singleton pattern."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, config_path: str | None = None) -> None:
        """Initialize the logger with configuration from file.
        
        Args:
            config_path: Configuration path. If omitted, use LOG_CONFIG_PATH or
                ``logging_config.yaml`` in the parent of the logger package.
        """
        if not hasattr(self, '_initialized'):
            self._root_logger = logging.getLogger("wowberg")
            # Defer config loading to avoid circular imports
            self._config(config_path or os.getenv("LOG_CONFIG_PATH", None))
            self._initialized = True
    
    @classmethod
    def _config(cls, config_path: str | None = None) -> None:
        """Load logging configuration from file.
        
        Args:
            config_path: Path to a YAML or JSON configuration. If omitted, use
                ``logging_config.yaml`` in the parent of the logger package.
        """
        
        # Initialize configuration file
        if config_path is None:
            config_path = str(Path(__file__).parent.parent / "logging_config.yaml")
        
        config_file = Path(config_path)
        
        # case: config file not found, fallback to basic configuration
        if not config_file.exists():
            # Fallback to basic configuration if file not found
            logging.basicConfig(
                level=logging.INFO,
                format="[%(asctime)s] {%(levelname)s} %(name)s: %(message)s",
            )
            return
        
        # case: load YAML config if pyyaml is available
        try:
            with open(config_file) as f:
                config = yaml.safe_load(f)
            logging.config.dictConfig(config)
        except (ImportError, yaml.YAMLError) as e:
            # Fallback if pyyaml not available or YAML parsing fails
            logging.basicConfig(
                level=logging.INFO,
                format="[%(asctime)s] {%(levelname)s} %(name)s: %(message)s",
            )
    
    @staticmethod
    def _get_logging_level(level_name: str) -> int:
        """Convert level name to Python logging level.
        
        Args:
            level_name: Level name (DEBUG, INFO, WARNING, CRITICAL).
        
        Returns:
            Python logging level integer.
        """
        level_map = {
            "DEBUG": logging.DEBUG,
            "INFO": logging.INFO,
            "WARNING": logging.WARNING,
            "CRITICAL": logging.CRITICAL,
            "TEST": logging.DEBUG,
        }
        return level_map.get(level_name.upper(), logging.INFO)

    @classmethod
    def log(cls, message: str, prefix: str = "INFO", handler: Optional[str] = None, args: Optional[dict] = None) -> None:
        """Log a message at the specified level to the specified logger.
        
        Ensures the singleton LogService is initialized before logging.
        
        Args:
            message: The log message.
            prefix: Log level name (INFO, WARNING, etc.). Defaults to INFO.
            handler: Logger suffix (e.g., '', 'auction', 'blizzard'). 
                    Empty string defaults to root 'wowberg' logger.
            args: Additional arguments to include in the log message.
        """
        # Ensure singleton is initialized
        cls()
        
        # Determine the logging level
        level = cls._get_logging_level(prefix)
        
        # Construct the logger key based on handler
        logger_key = f"{cls._app_name}.{handler}" if handler else cls._app_name
        
        # Find the logger instance with appropriate handlers
        logger = logging.getLogger(logger_key)
        logger.log(level, message, extra={"sub": args})

    def debug(self, message: str) -> None:
        """Log a debug-level message to the application logger.

        Args:
            message: Message to log.
        """
        self._root_logger.debug(message)

    def info(self, message: str) -> None:
        """Log an info-level message to the application logger.

        Args:
            message: Message to log.
        """
        self._root_logger.info(message)

    def warning(self, message: str) -> None:
        """Log a warning-level message to the application logger.

        Args:
            message: Message to log.
        """
        self._root_logger.warning(message)

    def critical(self, message: str) -> None:
        """Log a critical-level message to the application logger.

        Args:
            message: Message to log.
        """
        self._root_logger.critical(message)


__all__ = ["LogService"]
