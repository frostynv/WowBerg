"""Main entrypoint for non-HTTP startup tasks."""

import json
import threading
from typing import Callable

# Use UTC timestamps for fetch-based export filenames.
from datetime import datetime, timezone

from wowberg.blizzard_oath_client import BlizzardOAuthClient, BlizzardRegions
from wowberg.services import AuctionDataService
from wowberg.logger import LogService
from wowberg.schema import start_db
from wowberg.dockerizable import Dockerizable

LOCALE = "en_US"
UPDATE_INTERVAL_SECONDS = 10 * 60  # Wait 10 minutes between task passes.


class WowBerg(Dockerizable):
    """Run scheduled WowBerg data updates.

    Responsibility:
    - Initialize the database, run the update scheduler, and shut it down cleanly.

    Methods:
    - __init__(self): create the scheduler and data service.
    - _shutdown(self, signum, frame): handle process shutdown signals.
    - start_wowberg(self): initialize storage and keep the scheduler running.
    - shutdown_wowberg(self): stop scheduled work.
    """

    def __init__(self) -> None:
        """Create the scheduler and persistent data service."""
        super().__init__()  # ← Register signal handlers
        # Persistent data storage for WowBerg, such as cached auction data and metadata.
        self.scheduler = self.WowBergScheduler()
        self.data_service = self.WowBergData()

    def _shutdown(self, signum, frame):
        """Handle graceful shutdown on termination signals."""
        self.shutdown_wowberg()

    def start_wowberg(self) -> None:
        """Start the Blizzard update flow in the background and keep process alive."""
        LogService.log("Starting WowBerg ...", prefix=LogService.LoggingLevels.INFO)

        start_db()
        self.scheduler.start(tasks={"update_auction_data": self.data_service.run_update_auctions})

        # keep main thread alive to allow background scheduler to run, and listen for shutdown signals
        while not self.scheduler.termination_event.is_set():
            self.scheduler.termination_event.wait(1)

        LogService.log("Goodbye WowBerg", prefix=LogService.LoggingLevels.INFO)

    def shutdown_wowberg(self) -> None:
        """Stop the scheduler and perform any necessary cleanup."""
        self.scheduler.stop()
        LogService.log(
            "Shutdown sequence initiated...saving data...",
            prefix=LogService.LoggingLevels.INFO,
        )

    class WowBergScheduler:
        """Run registered tasks repeatedly on a background thread.

        Responsibility:
        - Coordinate task execution and support stopping and restarting the loop.

        Methods:
        - __init__(self, name): initialize scheduler state.
        - reset(self): clear the prior run state.
        - start(self, interval_seconds, tasks): start the scheduler thread.
        - stop(self): signal the scheduler thread to stop.
        - run(self, interval_seconds, tasks): execute tasks at the configured interval.
        - execute_tasks(self, tasks): run each registered task synchronously.
        """

        def __init__(self, name: str = "task-scheduler"):
            """Initialize scheduler state.

            Args:
                name: Name used in scheduler log messages.
            """
            self._name = name
            self.termination_event = threading.Event()
            self.thread: threading.Thread | None = None
            self.task_lock = threading.Lock()  # Ensure only one update task runs at a time
            self.task = {}

        # Utility methods for starting and stopping the scheduler

        def reset(self) -> None:
            """Reset the scheduler to its initial state."""
            self.termination_event.clear()
            self.thread = None
            self.task = {}

        def start(
            self,
            interval_seconds: int = UPDATE_INTERVAL_SECONDS,
            tasks: dict[str, Callable] | None = None,
        ) -> None:
            """Start a background loop for the supplied tasks.

            Args:
                interval_seconds: Delay after each task pass before the next pass.
                tasks: Mapping of task names to callables.
            """

            # Guard: Singleton thread for scheduler
            if self.thread and self.thread.is_alive():
                LogService.log(
                    "Scheduler is already running. No action taken.",
                    prefix=LogService.LoggingLevels.WARN,
                )
                return
            # Reset the stop event
            self.reset()
            self.task = tasks or {}
            # Create and start the thread for the scheduler loop
            self.thread = threading.Thread(
                target=self.run,
                args=(interval_seconds, self.task),
                name="wowberg-auction-updater",
                daemon=True,
            )
            LogService.log(
                f'Starting "{self._name}"',
                prefix=LogService.LoggingLevels.INFO,
                args={
                    "Interval": interval_seconds,
                    "Tasks": list(tasks.keys()) if tasks else "EMPTY",
                },
            )
            self.thread.start()

        def stop(self) -> None:
            """Signal the background scheduler loop to stop."""
            # Flag: wakes scheduler thread
            self.termination_event.set()

        def run(self, interval_seconds: int, tasks: dict[str, Callable]) -> None:
            """Execute tasks repeatedly until the stop event is set.

            Args:
                interval_seconds: Delay after each task pass.
                tasks: Mapping of task names to callables.
            """
            while not self.termination_event.is_set():
                try:
                    self.execute_tasks(tasks)
                except Exception as e:
                    LogService.log(
                        f"Error occurred: {e}",
                        prefix=LogService.LoggingLevels.CRITICAL,
                    )

                # case: wait for configured interval
                # case: if stop event is set, activate thread, and break current loop to stop scheduler
                if self.termination_event.wait(interval_seconds):
                    break

        def execute_tasks(self, tasks: dict[str, Callable]) -> None:
            """Execute tasks synchronously, logging each outcome.

            Args:
                tasks: Mapping of task names to callables.
            """
            for task_name, task_func in tasks.items():
                with self.task_lock:
                    LogService.log(
                        f'Started task: "{task_name}"',
                        prefix=LogService.LoggingLevels.INFO,
                    )
                    try:
                        task_func()
                        LogService.log(
                            f'Completed task: "{task_name}"',
                            prefix=LogService.LoggingLevels.INFO,
                        )
                    except Exception as e:
                        LogService.log(
                            f'Error in task "{task_name}": {e}',
                            prefix=LogService.LoggingLevels.CRITICAL,
                        )

    class WowBergData:
        """Coordinate Blizzard authentication, auction updates, and JSON exports.

        Responsibility:
        - Reuse the API client and auction cache across scheduled update cycles.

        Methods:
        - __init__(self): create the persistent Blizzard client and auction service.
        - run_update_auctions(self): authenticate and start an auction update.
        - fetch_and_export_auctions(self, region, realm_name): fetch and export current data.
        """

        def __init__(self) -> None:
            """Create the persistent Blizzard client and auction service."""
            # Kept across scheduler cycles so the token and Last-Modified cache are reused.
            self.blizzard_client = BlizzardOAuthClient(region=BlizzardRegions.US)
            self.auction_service = AuctionDataService(client=self.blizzard_client)

        def run_update_auctions(self) -> None:
            """Ensure a valid Blizzard token, then fetch and export auction data."""
            try:
                self.blizzard_client.get_token()
            except Exception as e:
                LogService.log(
                    f"Token Service: {e}",
                    prefix=LogService.LoggingLevels.CRITICAL,
                    handler="blizzard",
                )
                return

            self.fetch_and_export_auctions(
                region=BlizzardRegions.US,
                realm_name="ursin",
            )

        def fetch_and_export_auctions(
            self,
            region: BlizzardRegions,
            realm_name: str,
        ) -> None:
            """Fetch auction data and export the new or cached payload as JSON.

            Args:
                region: Blizzard region for the auction data.
                realm_name: Realm slug used to look up its connected realm.
            """
            auction_service = self.auction_service
            try:
                auction_service.update_all_auctions(
                    region=region, realm_name=realm_name, cached=True
                )
            except Exception as e:
                LogService.log(
                    f"Auction Service: {e}",
                    prefix=LogService.LoggingLevels.CRITICAL,
                    handler="blizzard",
                )
                return

            fetch_timestamp = datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H-%M-%SZ"
            )
            auction_data = auction_service.data
            filename = f"./export_json/{region}_{realm_name}_{fetch_timestamp}.json"
            try:
                with open(filename, "w", encoding="utf-8") as file:
                    json.dump(auction_data, file)
                LogService.log(
                    f'Exported auction data to JSON file: "{filename}"',
                    prefix=LogService.LoggingLevels.INFO,
                    handler="blizzard",
                )
            except Exception as e:
                LogService.log(
                    f"Error exporting auction data: {e}",
                    prefix=LogService.LoggingLevels.CRITICAL,
                    handler="blizzard",
                )


if __name__ == "__main__":
    wowberg = WowBerg()
    wowberg.start_wowberg()
