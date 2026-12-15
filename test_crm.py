import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from crm import Conflict, initialise, receive
from demo import run


class IntegrationTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "crm.sqlite"
        initialise(self.path)
        self.data = {
            "event_id": "e1",
            "lead_id": "101",
            "version": 1,
            "status": "new",
            "service": "bot",
        }

    def send(self, **changes):
        return receive(self.path, dict(self.data, **changes))

    def test_http_sequence(self):
        rows = run()
        self.assertEqual(
            [r["result"] for r in rows],
            ["created", "duplicate", "updated", "updated", "stale"],
        )
        self.assertEqual(rows[-1]["status"], "won")
        self.assertEqual(rows[-1]["version"], 3)

    def test_replay_after_restart(self):
        self.send()
        initialise(self.path)
        self.assertEqual(self.send()["result"], "duplicate")

    def test_same_version_new_delivery_id(self):
        self.send()
        self.assertEqual(self.send(event_id="e2")["result"], "unchanged")

    def test_key_reuse_is_rejected(self):
        self.send()
        with self.assertRaises(Conflict):
            self.send(lead_id="102")
        self.assertEqual(self.send(event_id="e2", lead_id="102")["result"], "created")

    def test_bad_version_rolls_back_event(self):
        self.send()
        with self.assertRaises(Conflict):
            self.send(event_id="e2", status="won")
        self.assertEqual(
            self.send(event_id="e2", status="won", version=2)["result"], "updated"
        )

    def test_older_snapshot_arrives_last(self):
        self.send(event_id="e3", version=3, status="won")
        self.assertEqual(self.send()["status"], "won")

    def test_validation(self):
        for changes in (
            {"version": True},
            {"version": 0},
            {"version": 2**64},
            {"lead_id": ""},
            {"service": None},
            {"status": "unknown"},
            {"extra": 1},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.send(**changes)
        self.assertEqual(self.send()["result"], "created")

    def test_concurrent_deliveries(self):
        with ThreadPoolExecutor(max_workers=4) as threads:
            results = list(threads.map(lambda _: self.send()["result"], range(8)))
        self.assertEqual(results.count("created"), 1)
        self.assertEqual(results.count("duplicate"), 7)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM deals").fetchone()[0], 1)
