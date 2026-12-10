"""Exercise the same offline entry point used in the demo."""
from datetime import date
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import relate

from graph.crew.ingestor import ingest
from graph.crew.test_common import DATA


class RunTest(unittest.TestCase):
    def test_raw_snapshot_counts_and_offline_cli(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "test.rl"
            copyfile(DATA / "tokenstation.rl", path)
            g = relate.Database(str(path))
            snapshots = DATA / "snapshots"
            self.assertEqual(ingest(g, snapshots), {
                "metrics": sum(len(json.loads(p.read_text())["rows"]) for p in snapshots.glob("*-metrics.json")),
                "holdings": sum(len(json.loads(p.read_text())["rows"]) for p in snapshots.glob("*-holdings-*.json")),
            })
            g.close()
            day = date.fromisoformat(next(snapshots.glob("*-metrics.json")).name[:10])
            result = subprocess.run(
                [sys.executable, "graph/crew/run.py", "all", "--offline", "--database", str(path),
                 "--reports", directory, "--as-of", day.isoformat()],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout.count("success"), 7)
            self.assertTrue((root / f"state-of-the-graph-{day}.md").is_file())
