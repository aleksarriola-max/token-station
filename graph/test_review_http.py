import functools
import json
from pathlib import Path
from http.server import ThreadingHTTPServer
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import Request, urlopen
import unittest

import relate

from review import apply_on, initialize, transaction
from serve_audit import Handler
from test_review import PERSONA, publication


class ReviewHttpTest(unittest.TestCase):
    def test_browser_contract_exposes_both_revisions_after_publication(self):
        with TemporaryDirectory() as directory:
            workspace = Path(directory) / "audit.rl"
            initialize(workspace, bootstrap_latest=False)
            with ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, workspace=workspace)) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_port}/api/reviews"
                try:
                    form = {"origin": "buidl", "target": "ousg", "persona": PERSONA}
                    with urlopen(Request(base, data=json.dumps(form).encode(),
                                         headers={"Content-Type": "application/json"})) as response:
                        saved = json.load(response)
                        self.assertEqual(response.status, 201)
                    with relate.connect(str(workspace)) as conn:
                        with transaction(conn):
                            apply_on(conn, publication("2026-12-09"))
                    with urlopen(base + "/" + saved["id"]) as response:
                        revisions = json.load(response)["revisions"]
                        self.assertEqual([r["sequence"] for r in revisions], [2, 1])
                        self.assertEqual(revisions[0]["trigger"], publication("2026-12-09"))
                        self.assertTrue(revisions[0]["recorded_at"])
                        self.assertTrue(revisions[1]["result"]["tax_rules"][0]["source_url"])
                    with urlopen(base) as response:
                        self.assertEqual(json.load(response)["audits"][0]["revisions"], 2)
                finally:
                    server.shutdown()
                    thread.join()
