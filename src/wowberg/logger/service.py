"""Wrap Python's standard logging module for WowBerg.

LogService selects named Python loggers and forwards messages to them. Python's
logging configuration determines where those messages go and how they appear.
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
    """Provide a process-wide singleton wrapper around Python's logging module.

    Contract:
        Singleton:
            - Reuse the same LogService instance for the lifetime of the
              process. It is not persisted across process restarts.
        Configuration:
            - The first initialization loads the supplied config path, or
              LOG_CONFIG_PATH, or the module-relative default path.
            - A missing file or YAML parsing error falls back to Python's
              basic logging configuration. Later initializations do not
              reload the configuration.
            - Logging configuration defines logger names and levels,
              handlers and their destinations and levels, formatters, and
              whether messages propagate to parent loggers.
        Logger selection:
            - log() builds a logger key, the name passed to logging.getLogger().
              It combines APP_CODE (default "wowberg") with an optional
              dot-separated handler suffix.
            - For example, no suffix selects "wowberg"; "blizzard" selects
              "wowberg.blizzard". The key is a logger name, not a file name
              or a logging handler.
            - A matching logger uses its settings from the loaded configuration.
              Python also permits names not explicitly listed in the file;
              their behavior depends on logger hierarchy and propagation.
        Repository configuration:
            - When the repository's logging_config.yaml is loaded, "wowberg"
              logs INFO and above to the console.
            - "wowberg.auction" and "wowberg.blizzard" log DEBUG and above to
              the console and their respective files in ./logs.
            - "sqlalchemy.engine" logs INFO and above to ./logs/sqlalchemy.log.
              The root logger sends WARNING and above to the console.
            - Console output uses the custom color formatter. File output uses
              a detailed formatter with time, logger, level, and source location.
              The named loggers above do not propagate to their parents.
        Messages:
            - log() converts the requested level and forwards the message and
              optional details to the selected logger.
            - The debug(), info(), warning(), and critical() methods use the
              "wowberg" logger directly.

    Methods:
    - __init__(self, config_path): initialize the singleton logging configuration.
    - log(cls, message, prefix, handler, args): log through a selected named logger.
    - debug(self, message): log a debug message through the wowberg logger.
    - info(self, message): log an informational message.
    - warning(self, message): log a warning message.
    - critical(self, message): log a critical message.
    """

    _instance: ClassVar[LogService | None] = None
    _app_name: str = os.getenv("APP_CODE", "wowberg")
    
    class LoggingLevels(str,Enum):
        """Names mapped to Python logging levels.

        Contract:
            Levels:
                - Members supply supported level names to LogService.log().

        Methods:
        - No public methods; use the enum members as level names.
        """
        TEST = "DEBUG"
        INFO = "INFO"
        WARN = "WARNING"
        CRITICAL = "CRITICAL"

    def __new__(cls):
        """Return the shared instance, creating it on first use."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, config_path: str | None = None) -> None:
        """Initialize logging once, using the first supplied configuration.
        
        Args:
            config_path: YAML or JSON configuration path. If omitted, use
                LOG_CONFIG_PATH or ``logging_config.yaml`` in the parent of
                the logger package. Ignored after the first initialization.
        """
        if not hasattr(self, '_initialized'):
            self._root_logger = logging.getLogger("wowberg")
            # Defer config loading to avoid circular imports
            self._config(config_path or os.getenv("LOG_CONFIG_PATH", None))
            self._initialized = True
    
    @classmethod
    def _config(cls, config_path: str | None = None) -> None:
        """Load Python logging configuration or use its basic fallback.

        A missing file or YAML parsing error uses basic INFO-level logging.
        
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
        """Convert a level name to a Python logging level, defaulting to INFO.
        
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
        """Forward a message to a named Python logger.

        The logger key is the name used by logging.getLogger(), not an output
        destination. With the default APP_CODE, handler="blizzard" selects
        "wowberg.blizzard"; no handler selects "wowberg". If the loaded
        configuration defines that name, its level, handlers, and propagation
        settings apply. Each handler selects its destination and formatter.
        Unknown names remain valid Python loggers and follow the logger hierarchy.
        
        Args:
            message: The log message.
            prefix: Log level name. Unknown names default to INFO.
            handler: Optional suffix added to APP_CODE to form the logger key.
            args: Optional details stored on the log record as ``sub``;
                their display depends on the configured formatter.
        """
        # cls is the LogService class; calling it creates or reuses its singleton.
        # Its initializer loads the logging configuration only on the first call.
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
