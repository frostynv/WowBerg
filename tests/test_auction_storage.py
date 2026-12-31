"""Verify auction snapshot persistence and fetch-task integration."""

import unittest
from datetime import datetime, timezone
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from sqlalchemy.dialects import postgresql

from wowberg.blizzard_oath_client import BlizzardOAuthClient
from wowberg.run import WowBerg
from wowberg.schema.database import PostgresAuctionRepository
from wowberg.services.auction import AuctionDataService


class PostgresAuctionRepositoryTests(unittest.TestCase):
    """Verify active snapshot upserts preserve first-seen timestamps."""

    def setUp(self):
        self.session = MagicMock()
        self.session_context = MagicMock()
        self.session_context.__enter__.return_value = self.session
        self.session.begin.return_value.__enter__.return_value = None
        self.session_factory = Mock(return_value=self.session_context)
        self.store = PostgresAuctionRepository(self.session_factory)

    def test_upsert_conflict_updates_last_seen_but_not_created_on(self):
        observed_at = datetime(2026, 12, 23, 21, 0, tzinfo=timezone.utc)
        listing = {
            "id": 987,
            "item": {
                "id": 456,
                "modifiers": [{"type": 9, "value": 88}],
                "context": 1,
                "bonus_lists": [6659],
                "pet_breed_id": 18,
                "pet_level": 1,
                "pet_quality_id": 3,
                "pet_species_id": 2836,
            },
            "quantity": 3,
            "buyout": 900,
            "bid": 700,
            "time_left": "LONG",
            "unexpected": {"not": "stored"},
        }
        self.store.upsert_active_snapshot(
            connected_realm_id="123",
            auctions=[listing],
            observed_at=observed_at,
        )

        row = PostgresAuctionRepository._to_row("123", listing, observed_at)
        self.assertEqual(row["modifiers"], [{"type": 9, "value": 88}])
        self.assertEqual(row["bonus_lists"], [6659])
        self.assertEqual(row["pet_species_id"], 2836)
        self.assertEqual(row["bid"], 700)
        self.assertNotIn("payload", row)
        self.assertNotIn("unexpected", row)

        self.session.execute.assert_called_once()
        statement = self.session.execute.call_args.args[0]
        sql = str(statement.compile(dialect=postgresql.dialect()))
        insert_clause, update_clause = sql.split("DO UPDATE SET", maxsplit=1)
        self.assertIn("ON CONFLICT (connected_realm_id, auction_id)", insert_clause)
        self.assertIn("created_on", insert_clause)
        self.assertIn("last_seen", update_clause)
        self.assertNotIn("created_on", update_clause)
        self.assertNotIn("payload", sql)

    def test_invalid_listing_fails_before_opening_a_database_session(self):
        with self.assertRaisesRegex(ValueError, "integer id"):
            self.store.upsert_active_snapshot(
                connected_realm_id="123",
                auctions=[{"id": "not-an-integer"}],
                observed_at=datetime.now(timezone.utc),
            )

        self.session_factory.assert_not_called()


class AuctionFetchStatusTests(unittest.TestCase):
    """Verify fresh-data status is passed to the persistence task."""

    def _data_service(self, data_modified):
        service = WowBerg.WowBergData.__new__(WowBerg.WowBergData)
        service.data_modified = False
        service.auction_service = Mock()
        service.blizzard_client = Mock()
        service.auction_service.is_modified.return_value = data_modified
        service.auction_service.data = {
            "auctions": [
                {
                    "id": 987,
                    "item": {"id": 456},
                    "quantity": 3,
                    "buyout": 900,
                    "time_left": "LONG",
                }
            ]
        }
        return service

    def test_fresh_snapshot_marks_service_data_for_persistence(self):
        service = self._data_service(data_modified=True)
        region = Mock()
        with patch(
            "wowberg.run.RealmDataService.get_connect_realm_id", return_value="123"
        ), patch("builtins.open"), patch("wowberg.run.json.dump"), patch(
            "wowberg.run.LogService.log"
        ):
            service.fetch_and_export_auctions(region=region, realm_name="ursin")

        service.auction_service.update_all_auctions.assert_called_once_with(
            connected_realm_id="123", region=region, cached=True
        )
        self.assertTrue(service.data_modified)

    def test_unchanged_cached_snapshot_is_not_marked_for_persistence(self):
        service = self._data_service(data_modified=False)
        with patch(
            "wowberg.run.RealmDataService.get_connect_realm_id", return_value="123"
        ), patch("builtins.open"), patch("wowberg.run.json.dump"), patch(
            "wowberg.run.LogService.log"
        ):
            service.fetch_and_export_auctions(region=Mock(), realm_name="ursin")

        self.assertFalse(service.data_modified)
        service.auction_service.update_all_auctions.assert_not_called()


class AuctionTaskRegistrationTests(unittest.TestCase):
    """Verify fetch and persistence run as ordered scheduler tasks."""

    def test_persistence_follows_the_fetch_task(self):
        scheduler = Mock()
        scheduler.termination_event = Event()
        scheduler.termination_event.set()
        service = WowBerg.__new__(WowBerg)
        service.scheduler = scheduler
        service.data_service = Mock()
        service.auction_store = Mock()

        with patch("wowberg.run.start_db"), patch("wowberg.run.LogService.log"):
            service.start_wowberg()

        tasks = scheduler.start.call_args.kwargs["tasks"]
        self.assertEqual(
            list(tasks),
            ["update_auction_data", "persist_auction_data"],
        )
        self.assertIs(
            tasks["update_auction_data"],
            service.data_service.run_update_auctions,
        )
        self.assertEqual(tasks["persist_auction_data"], service.persist_auction_data)

    def test_persistence_reads_auction_service_data_and_clears_status(self):
        auction_service = Mock()
        auction_service.data_realm = "123"
        auction_service.data = {"auctions": [{"id": 987}]}
        service = WowBerg.__new__(WowBerg)
        service.data_service = SimpleNamespace(
            data_modified=True,
            auction_service=auction_service,
        )
        service.auction_store = Mock()

        service.persist_auction_data()

        call = service.auction_store.upsert_active_snapshot.call_args.kwargs
        self.assertEqual(call["connected_realm_id"], "123")
        self.assertIs(call["auctions"], auction_service.data["auctions"])
        self.assertIsInstance(call["observed_at"], datetime)
        self.assertFalse(service.data_service.data_modified)


class AuctionConditionalRequestTests(unittest.TestCase):
    """Verify freshness checks use the connected-realm ID."""

    def test_is_modified_uses_connected_realm_and_cached_timestamp(self):
        client = MagicMock(spec=BlizzardOAuthClient)
        client.get_token.return_value = "test-token"
        service = AuctionDataService(client)
        fresh = MagicMock(status_code=200, headers={"Last-Modified": "test-date"})
        fresh.json.return_value = {"auctions": []}
        unchanged = MagicMock(status_code=304)
        unchanged.__enter__.return_value = unchanged

        with patch(
            "wowberg.services.auction.requests.get", side_effect=[fresh, unchanged]
        ), patch("wowberg.services.auction.LogService.log"):
            service.update_all_auctions(connected_realm_id="123", cached=True)
            self.assertEqual(service.data_realm, "123")

            is_modified = service.is_modified(connected_realm_id="123")
            self.assertFalse(is_modified)
            self.assertEqual(service.data, {"auctions": []})


if __name__ == "__main__":
    unittest.main()
