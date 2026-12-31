"""Connect process shutdown signals to an application's cleanup routine."""

import signal
import sys
import threading
from abc import ABC, abstractmethod
from wowberg.logger.service import LogService

class Dockerizable(ABC):
    """Let an application clean up when it receives a shutdown request.

    This class works inside or outside Docker. It does not deploy or manage
    containers.

    Triggers:
    - SIGTERM: typically sent when Docker stops the container.
    - SIGINT: typically sent when the user presses Ctrl+C.

    Either signal calls the application's _shutdown() method.

    After cleanup:
    - On success, the application must finish exiting on its own.
    - If cleanup raises an exception, log it and exit with status 1.
    - WowBerg signals its scheduler to stop, allowing its main loop to finish.
      It does not wait for an active task to complete.

    Contract:
    - A class that inherits from Dockerizable must implement
      _shutdown(signum, frame) to clean up its own resources.
    - Its initializer must call super().__init__() on the main thread to
      install the handlers. These replace any existing handlers for SIGTERM
      and SIGINT in the process.

    Methods:
    - __init__(self): register shutdown handlers.
    - register_shutdown_handlers(self): install SIGTERM and SIGINT handlers.
    - _handle_signal(self, signum, frame): dispatch a signal to cleanup.
    - _shutdown(self, signum, frame): define the subclass's cleanup routine.
    """
    
    def __init__(self):
        """Attempt to register process shutdown handlers on construction."""
        self.register_shutdown_handlers()
    
    def register_shutdown_handlers(self):
        """Install process-wide SIGTERM and SIGINT handlers on the main thread.

        Log a warning instead of registering when called from another thread.
        Registration failures are also logged; a failure may leave only some
        handlers installed.
        """
        # Only register signal handlers if we're in the main thread
        if threading.current_thread() is threading.main_thread():
            try:
                # This catches Docker Compose Down (SIGTERM)
                signal.signal(signal.SIGTERM, self._handle_signal)
                # This catches Ctrl+C locally (SIGINT)
                signal.signal(signal.SIGINT, self._handle_signal)
            except Exception as e:
                LogService.log(
                    f"Failed to register signal handlers: {e}",
                    prefix=LogService.LoggingLevels.WARN
                )
        else:

            LogService.log(
                "Not registering signal handlers: not running in main thread",
                prefix=LogService.LoggingLevels.WARN
            )
    
    def _handle_signal(self, signum, frame):
        """Invoke subclass cleanup for a received signal.

        Args:
            signum: Number of the received signal.
            frame: Current stack frame supplied by Python's signal handler.

        If cleanup raises an exception, log it as critical and exit with
        status 1. Otherwise, return without forcing the process to exit.
        """
        try:
            self._shutdown(signum, frame)
        except Exception as e:
            from wowberg.logger.service import LogService
            LogService.log(
                f"Error during shutdown: {e}",
                prefix=LogService.LoggingLevels.CRITICAL
            )
            sys.exit(1)
    
    @abstractmethod
    def _shutdown(self, signum, frame):
        """Perform subclass-specific cleanup after a shutdown signal.

        Args:
            signum: Number of the received signal.
            frame: Current stack frame supplied by Python's signal handler.
        """
        pass
        
__all__ = ["Dockerizable"]
