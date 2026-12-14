import sqlite3
import unittest
from datetime import datetime, timezone
import flights


class Tracker(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        self.c.executescript(flights.SCHEMA)
        self.receiver = dict(lat=40, lon=-100)
        self.plane = dict(
            hex="abc123",
            flight=" EXM123 ",
            lat=40.01,
            lon=-100,
            alt_baro=12345,
            gs=200,
            seen_pos=1,
        )

    def sample(self, *items, now=1000):
        return flights.nearby(
            self.receiver, dict(now=now, aircraft=list(items)), 5, 35000, now
        )

    def history(self, now):
        return flights.history(self.c, datetime.fromtimestamp(now, timezone.utc))

    def test_empty_and_filters(self):
        self.assertEqual(self.sample(), [])
        self.assertEqual(
            self.sample(
                {},
                *[
                    dict(self.plane, **v)
                    for v in (
                        dict(alt_baro="ground"),
                        dict(alt_baro=40000),
                        dict(lat=41),
                        dict(seen_pos=45),
                    )
                ],
            ),
            [],
        )
        with self.assertRaises(ValueError):
            flights.nearby(self.receiver, dict(now=1000, aircraft=[]), 5, 35000, 1500)

    def test_pass(self):
        for t, lat in [(1000, 40.04), (1010, 40.01), (1020, 40.02)]:
            flights.record(self.c, self.sample(dict(self.plane, lat=lat), now=t), t)
        rows = self.history(1020)
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0]["miles"], 0.691, places=2)
        self.assertEqual(rows[0]["mph"], 230)
        self.assertEqual(rows[0]["flight"], "EXM123")
        flights.record(self.c, self.sample(self.plane, now=1500), 1500)
        self.assertEqual(len(self.history(1500)), 2)
        self.assertFalse(self.history(90000))

    def test_settings(self):
        flights.configure(self.c, "192.168.1.10", 3, 20000)
        self.assertEqual(flights.settings(self.c), ("192.168.1.10", 3, 20000))
        with self.assertRaises(ValueError):
            flights.configure(self.c, "8.8.8.8", 3, 20000)
