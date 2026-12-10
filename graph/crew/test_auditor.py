"""Run the Auditor against an isolated graph fixture seeded with raw evidence."""
import json
from datetime import date
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

import relate

from graph.crew.auditor import audit
from graph.crew.test_common import DATA
from graph.seed import replay_token_station


class AuditorTest(unittest.TestCase):
    def test_detections_and_resolution(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.rl"
            copyfile(DATA / "tokenstation.rl", path)
            g = relate.Database(str(path))
            findings = audit(g, date(2026, 12, 9))
            indexed = {(f["kind"], f["fund"], f["field"]): f["id"] for f in findings}
            with replay_token_station() as raw:
                roles = raw.execute(
                    "SELECT product_id, field, status FROM facts WHERE superseded_at IS NULL "
                    "AND field IN ('custodian', 'auditor')"
                ).fetchall()
                funds = {row[0] for row in raw.execute("SELECT id FROM products")}
            curated = json.loads((DATA / "curated/service-providers.json").read_text())["rows"]
            roles += [{"product_id": r["fund"], "field": r["role"], "status": r["status"]}
                      for r in curated if r["role"] in {"auditor", "custodian"}]
            expected = {(r["status"], r["product_id"], r["field"]) for r in roles
                        if r["status"] in {"conflicting", "unconfirmed"}}
            expected |= {("orphan", fund, role) for fund in funds for role in ("custodian", "auditor")
                         if not any((r["product_id"], r["field"]) == (fund, role) for r in roles)}
            actual = {key for key in indexed if key[0] in {"conflicting", "unconfirmed", "orphan"}
                      and key[2] in {"custodian", "auditor"}}
            self.assertEqual(actual, expected)
            finding = indexed["unconfirmed", "usyc", "custodian"]
            g.execute("MATCH (:Fund {id:'usyc'})-[h:HAS_FACT {field:'custodian'}]->(:Source) "
                      "SET h.status='confirmed'")
            audit(g, date(2026, 12, 9))
            self.assertEqual(g.execute(
                "MATCH (f:Finding {id:$id}) RETURN f.status AS status", {"id": finding}
            ).data, [{"status": "resolved"}])
