"""Exercise capture with the real checked-in API response."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from capture_metrics import capture

RAW = Path(__file__).resolve().parents[1] / "data/snapshots/2026-12-09-metrics.json"


class CaptureTest(unittest.TestCase):
    def test_real_response_is_saved_once_using_source_date(self):
        rows = json.loads(RAW.read_text())["rows"]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            _, path = capture(rows, root)
            self.assertEqual(path.name, RAW.name)
            self.assertFalse(path.exists())
            _, path = capture(rows, root, write=True)
            self.assertEqual(json.loads(path.read_text())["rows"], rows)
            message, repeated = capture(rows, root, write=True)
            self.assertIn("No newer source snapshot", message)
            self.assertIsNone(repeated)
            self.assertEqual(list(root.iterdir()), [path])

    def test_duplicate_row_is_rejected(self):
        rows = json.loads(RAW.read_text())["rows"]
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "duplicate"):
                capture([*rows, rows[0]], Path(directory), write=True)


if __name__ == "__main__":
    unittest.main()
