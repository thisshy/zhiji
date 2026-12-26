"""Local SQLite format and compatibility with existing records."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.common import connect, get, init_db, put


class StoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        init_db(self.root)

    def test_schema_and_existing_records(self):
        with connect(self.root) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual(tables, {"local_threads", "settings", "replica"})
            db.execute(
                """INSERT INTO replica VALUES ('memory:a', 'memory', '{"title":"记录"}', 250, 'desktop', 0, 13)"""
            )
        init_db(self.root)
        with connect(self.root) as db, patch("backend.common.time.time_ns", return_value=1000):
            self.assertEqual(get(db, "memory:a"), {"title": "记录"})
            self.assertFalse(put(db, "memory:a", {"title": "记录"}, "laptop"))
            self.assertTrue(put(db, "memory:a", {"title": "记录"}, "laptop", deleted=True))
            self.assertIsNone(get(db, "memory:a"))
            self.assertEqual(
                db.execute("SELECT body,rev,origin,deleted,seq FROM replica").fetchone(),
                ("{}", 251, "laptop", 1, 14),
            )
            self.assertFalse(put(db, "memory:a", {}, "laptop", deleted=True))
            self.assertTrue(put(db, "memory:a", {"title": "恢复"}, "laptop"))
            self.assertEqual(
                db.execute("SELECT rev,deleted,seq FROM replica").fetchone(), (252, 0, 15)
            )

    def test_canonical_json_monotonic_revisions_and_rollback(self):
        with connect(self.root) as db, patch("backend.common.time.time_ns", return_value=20000):
            self.assertTrue(put(db, "message:a", {"b": 3, "a": "星"}, "laptop"))
            self.assertFalse(put(db, "message:a", {"a": "星", "b": 3}, "laptop"))
            self.assertTrue(put(db, "message:b", {}, "laptop"))
            self.assertEqual(
                db.execute("SELECT body,rev,seq FROM replica ORDER BY seq").fetchall(),
                [('{"a":"星","b":3}', 20, 1), ("{}", 21, 2)],
            )
            db.rollback()
            self.assertEqual(db.execute("SELECT count(*) FROM replica").fetchone()[0], 0)
            for key, data in [("private:a", {}), ("message:a", {"a": float("nan")})]:
                with self.assertRaises(ValueError):
                    put(db, key, data, "laptop")
