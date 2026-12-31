"""Start the background auction update service, separate from the HTTP API.

Run this module to initialize database tables, periodically fetch Blizzard
auction data, and export it as JSON. The service runs until it receives a
shutdown signal.
"""

import json
import threading
from collections.abc import Mapping, Sequence
from typing import Any, Callable, cast

# Use UTC timestamps for fetch-based export filenames.
from datetime import datetime, timezone

from wowberg.blizzard_oath_client import BlizzardOAuthClient, BlizzardRegions
from wowberg.services import AuctionDataService
from wowberg.services.realm import RealmDataService
from wowberg.logger import LogService
from wowberg.schema import SessionLocal, start_db
from wowberg.schema.database import AuctionSnapshotStore, PostgresAuctionRepository
from wowberg.dockerizable import Dockerizable

LOCALE = "en_US"
UPDATE_INTERVAL_SECONDS = 10 * 60  # Wait 10 minutes between task passes.


class WowBerg(Dockerizable):
    """Start and stop the background auction update service.

    Contract:
        Startup:
            - Create database tables and start the auction update scheduler.
            - Keep the main thread running until the scheduler is stopped.
        Updates:
            - Start an update immediately, then wait 10 minutes after each
              task pass before starting another.
            - Authenticate with Blizzard, fetch US Ursin auction data, and
              export it.
            - Persist fresh auction service data in the next scheduled task
              before the interval wait begins.
        Shutdown:
            - SIGTERM or SIGINT signals the scheduler to stop and lets the
              main loop exit without waiting for an active update to finish.

    Methods:
    - __init__(self): create the scheduler, fetch service, and auction store.
    - _shutdown(self, signum, frame): handle process shutdown signals.
    - start_wowberg(self): initialize storage and keep the scheduler running.
    - shutdown_wowberg(self): stop scheduled work.
    - persist_auction_data(self): upsert fresh data from the auction service.
    """

    def __init__(self) -> None:
        """Create the scheduler and persistent data service."""
        super().__init__()  # ← Register signal handlers
        # Persistent data storage for WowBerg, such as cached auction data and metadata.
        self.scheduler = self.WowBergScheduler()
        self.auction_store: AuctionSnapshotStore = PostgresAuctionRepository(
            session_factory=SessionLocal
        )
        self.data_service = self.WowBergData()

    def persist_auction_data(self) -> None:
        """Upsert fresh auction service data after a modified response."""
        if not self.data_service.data_modified:
            return

        auction_service = self.data_service.auction_service
        self.auction_store.upsert_active_snapshot(
            connected_realm_id=cast(str, auction_service.data_realm),
            auctions=cast(
                Sequence[Mapping[str, Any]],
                auction_service.data["auctions"],
            ),
            observed_at=datetime.now(timezone.utc),
        )
        self.data_service.data_modified = False

    def _shutdown(self, signum, frame):
        """Request scheduler shutdown after receiving a termination signal.

        Args:
            signum: Number of the received signal.
            frame: Current stack frame supplied by Python's signal handler.
        """
        self.shutdown_wowberg()

    def start_wowberg(self) -> None:
        """Create database tables and run auction updates until stopped.

        The scheduler runs on a background thread while the main thread waits
        for its stop event.
        """
        LogService.log("Starting WowBerg ...", prefix=LogService.LoggingLevels.INFO)

        start_db()
        self.scheduler.start(
            tasks={
                "update_auction_data": self.data_service.run_update_auctions,
                "persist_auction_data": self.persist_auction_data,
            }
        )

        # keep main thread alive to allow background scheduler to run, and listen for shutdown signals
        while not self.scheduler.termination_event.is_set():
            self.scheduler.termination_event.wait(1)

        LogService.log("Goodbye WowBerg", prefix=LogService.LoggingLevels.INFO)

    def shutdown_wowberg(self) -> None:
        """Signal the scheduler to stop without waiting for its thread."""
        self.scheduler.stop()
        LogService.log(
            "Shutdown sequence initiated...saving data...",
            prefix=LogService.LoggingLevels.INFO,
        )

    class WowBergScheduler:
        """Run registered tasks repeatedly on a background thread.

        Contract:
            Task execution:
                - Run named tasks one at a time, then wait before the next pass.
                - Start the first pass immediately. The default wait is 10
                  minutes after all tasks in a pass finish.
            Shutdown and restart:
                - Stop the loop when requested and allow it to start again.
                - Stopping wakes a waiting scheduler but does not interrupt
                  an active task or wait for the background thread to finish.
                - The thread is a daemon, so active work may be cut short
                  when the process exits.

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
            """Clear scheduler state without stopping an active thread."""
            self.termination_event.clear()
            self.thread = None
            self.task = {}

        def start(
            self,
            interval_seconds: int = UPDATE_INTERVAL_SECONDS,
            tasks: dict[str, Callable] | None = None,
        ) -> None:
            """Start a background loop for the supplied tasks if not running.

            If the scheduler thread is already alive, log a warning and
            leave it unchanged. Otherwise, clear prior state before starting.

            Args:
                interval_seconds: Wait after each task pass; defaults to 10 minutes.
                tasks: Named callables to run in order, or None for no tasks.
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
            """Request a stop without interrupting tasks or joining the thread."""
            # Flag: wakes scheduler thread
            self.termination_event.set()

        def run(self, interval_seconds: int, tasks: dict[str, Callable]) -> None:
            """Execute task passes until the stop event is set.

            Run a pass before waiting. Unexpected errors from a pass are
            logged, and the loop waits before trying again.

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
            """Execute named tasks in order, logging each outcome.

            A task exception is logged and does not prevent later tasks from
            running. Tasks that handle their own errors may return normally.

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
        """Fetch Blizzard auction data and export the cached response.

        Contract:
            Authentication and fetching:
                - Reuse the Blizzard client and in-memory cache between updates.
                - Obtain a valid token and request US Ursin auctions.
                - If the data has not changed, use the existing cached payload.
            Persistence status:
                - Mark changed data for the following scheduled storage task.
                - Keep auction payloads on AuctionDataService, without copying them.
            Export:
                - Write the payload to the existing export_json directory,
                  using the region, realm, and UTC fetch time in the filename.
            Errors:
                - Log authentication, fetch, and export errors rather than
                  retrying within the current update.

        Methods:
        - __init__(self): create the Blizzard client and update status.
        - run_update_auctions(self): authenticate and start an auction update.
        - fetch_and_export_auctions(self, region, realm_name): fetch and export current data.
        """

        def __init__(self) -> None:
            """Create the Blizzard client and initialize persistence status."""
            # Kept across scheduler cycles so the token and Last-Modified cache are reused.
            self.blizzard_client = BlizzardOAuthClient(region=BlizzardRegions.US)
            self.auction_service = AuctionDataService(client=self.blizzard_client)
            self.data_modified = False

        def run_update_auctions(self) -> None:
            """Get a valid token and update US Ursin auctions.

            Log authentication errors and skip the update when they occur.
            """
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

            Fetch or export errors are logged; a failed fetch skips the export.

            Args:
                region: Blizzard region for the auction data.
                realm_name: Realm slug used to look up its connected realm.
            """
            auction_service = self.auction_service
            try:
                connected_realm_id = RealmDataService(
                    client=self.blizzard_client
                ).get_connect_realm_id(
                    region=region,
                    realm_name=realm_name,
                )
                if connected_realm_id is None:
                    raise ValueError("Connected-realm ID is unavailable.")

                data_modified = auction_service.is_modified(
                    connected_realm_id=connected_realm_id,
                    region=region,
                )
                if data_modified:
                    auction_service.update_all_auctions(
                        connected_realm_id=connected_realm_id,
                        region=region,
                        cached=True,
                    )
                    self.data_modified = True
            except Exception as e:
                LogService.log(
                    f"Auction Service: {e}",
                    prefix=LogService.LoggingLevels.CRITICAL,
                    handler="blizzard",
                )
                return

            # Export the auction data to a JSON file with a timestamped filename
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
