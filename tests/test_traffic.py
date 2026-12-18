import csv
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archive_traffic as traffic


class ArchiveTests(unittest.TestCase):
    def test_overlap_and_failed_fetch(self):
        def capture(day, count):
            def read(gh, key):
                if key.startswith("popular/"):
                    return []
                return {key: [dict(timestamp=f"2026-01-{i:02}T00:00:00Z", count=count, uniques=1)
                              for i in [day-2, day-1]]}
            with patch.object(traffic, "fetch", side_effect=read):
                return traffic.archive(folder, "gh", datetime(2026, 1, day, tzinfo=timezone.utc))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            capture(3, 5)
            capture(4, 6)
            last = capture(4, 7)
            self.assertEqual(len(list(folder.glob("*.json"))), 2)
            with (folder / "daily.csv").open(newline="") as file:
                self.assertEqual([x["views"] for x in csv.DictReader(file)], ["5", "7", "7"])
            before = last.read_bytes()
            with patch.object(traffic, "fetch", side_effect=TimeoutError), self.assertRaises(TimeoutError):
                traffic.archive(folder, "gh", datetime(2026, 1, 4, tzinfo=timezone.utc))
            self.assertEqual(last.read_bytes(), before)

    def test_reject_public_worktree(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".git").mkdir()
            with self.assertRaises(ValueError):
                traffic.archive(Path(tmp) / "docs", "gh", datetime.now(timezone.utc))
