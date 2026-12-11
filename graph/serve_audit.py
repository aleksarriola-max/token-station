"""Serve Token Station and its local Relate audit workspace."""
import argparse
import functools
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import parse_qs, urlsplit

import relate

from review import sync_publications, curated_publications, WORKSPACE, history, initialize, list_audits, record, transaction
from switch_audit import audit
from fee_watch import current_fees, watch_fee
from candidates import decide, pending

WORKSPACE_LOCK = Lock()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, workspace=None, **kwargs):
        self.workspace = workspace
        super().__init__(*args, **kwargs)

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/api/switch-audit":
            params = parse_qs(url.query)
            try:
                self.send_json(audit(*(params.get(k, [""])[0] for k in ("origin", "target", "persona"))))
            except ValueError as exc:
                self.send_json({"error": str(exc)}, 400)
            return
        if url.path in ("/api/audit-packet", "/api/investigate", "/api/destinations", "/api/research-policy", "/api/fees", "/api/candidates", "/api/reviews") or url.path.startswith("/api/reviews/"):
            if self.workspace is None:
                self.send_json({"error": "Review workspace unavailable."}, 503)
                return
            key = url.path.removeprefix("/api/reviews/")
            with WORKSPACE_LOCK, relate.connect(str(self.workspace), read_only=True) as conn:
                if url.path == "/api/audit-packet":
                    from review import audit_packet
                    try:
                        self.send_json(audit_packet(conn, parse_qs(url.query).get("audit", [""])[0]))
                    except ValueError as exc:
                        self.send_json({"error": str(exc)}, 404)
                elif url.path == "/api/investigate":
                    from review import exposure_investigation
                    try:
                        self.send_json(exposure_investigation(conn, parse_qs(url.query).get("audit", [""])[0]))
                    except ValueError as exc:
                        self.send_json({"error": str(exc)}, 400)
                elif url.path == "/api/research-policy":
                    from review import compare_policy
                    params = parse_qs(url.query)
                    try:
                        origin, persona, maximum = (params.get(k, [""])[0] for k in ("origin", "persona", "maximum"))
                        self.send_json(compare_policy(conn, origin, persona, int(maximum)))
                    except ValueError as exc:
                        self.send_json({"error": str(exc)}, 400)
                elif url.path == "/api/destinations":
                    from review import compare_destinations
                    try:
                        self.send_json(compare_destinations(conn, parse_qs(url.query).get("audit", [""])[0]))
                    except ValueError as exc:
                        self.send_json({"error": str(exc)}, 400)
                elif url.path == "/api/fees":
                    self.send_json({"fees": current_fees(conn, parse_qs(url.query).get("audit", [""])[0])})
                elif url.path == "/api/candidates":
                    self.send_json({"candidates": pending(conn)})
                elif url.path == "/api/reviews":
                    self.send_json({"audits": list_audits(conn)})
                else:
                    items = history(conn, key)
                    self.send_json({"revisions": items}, 200 if items else 404)
            return
        if url.path in {"/api/verdicts", "/api/product", "/api/compare", "/api/health",
                        "/api/history", "/api/changes", "/api/products", "/api/facts", "/api/metrics", "/api/issuer/ousg"}:
            upstream = "https://token-station.aleksarriola.workers.dev" + url.path
            try:
                request = Request(upstream + ("?" + url.query if url.query else ""),
                                  headers={"User-Agent": "TokenStation/1.0", "Accept": "application/json"})
                with urlopen(request, timeout=15) as response:
                    self.send_json(json.load(response))
            except HTTPError as exc:
                self.send_json({"error": "Catalog request failed."}, exc.code)
            except (URLError, TimeoutError, ValueError):
                self.send_json({"error": "Catalog temporarily unavailable."}, 502)
            return
        return super().do_GET()

    def do_POST(self):
        if self.path not in ("/api/publications/check", "/api/reviews", "/api/candidates/decision", "/api/fees/watch", "/api/exposure-limit", "/api/research-policy", "/api/investigate", "/api/investigate/evidence"):
            self.send_json({"error": "Unknown route."}, 404)
            return
        if self.workspace is None:
            self.send_json({"error": "Review workspace unavailable."}, 503)
            return
        origin = self.headers.get("Origin")
        expected = f"http://127.0.0.1:{self.server.server_port}"
        if origin is not None and origin != expected:
            self.send_json({"error": "Cross-origin writes are unavailable."}, 403)
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json({"error": "Use application/json."}, 415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError("Invalid review request size.")
            payload = json.loads(self.rfile.read(length))
            if self.path == "/api/research-policy":
                from review import save_policy_watch
                if not isinstance(payload, dict) or set(payload) != {"origin", "target", "persona", "maximum"}:
                    raise ValueError("Provide a complete research policy.")
                with WORKSPACE_LOCK, relate.connect(str(self.workspace)) as conn, transaction(conn):
                    result = save_policy_watch(conn, **payload)
                self.send_json(result)
                return
            if self.path == "/api/publications/check":
                with WORKSPACE_LOCK, relate.connect(str(self.workspace)) as conn, transaction(conn):
                    result = sync_publications(conn, curated_publications())
                self.send_json(result)
                return
            if self.path == "/api/investigate/evidence":
                from candidates import stage_ustb_evidence
                with WORKSPACE_LOCK, relate.connect(str(self.workspace)) as conn, transaction(conn):
                    result = stage_ustb_evidence(conn, **payload)
                self.send_json(result)
                return
            if self.path == "/api/investigate":
                from review import exposure_investigation
                with WORKSPACE_LOCK, relate.connect(str(self.workspace)) as conn, transaction(conn):
                    result = exposure_investigation(conn, payload.get("audit"), save=True)
                self.send_json(result)
                return
            if self.path == "/api/exposure-limit":
                from review import set_limit
                with WORKSPACE_LOCK, relate.connect(str(self.workspace)) as conn, transaction(conn):
                    result = set_limit(conn, payload.get("audit"), payload.get("bps"))
                self.send_json(result)
                return
            if self.path == "/api/fees/watch":
                if not isinstance(payload, dict) or set(payload) != {"audit", "fund", "scope"} or not all(isinstance(v, str) for v in payload.values()):
                    raise ValueError("Invalid fee subscription.")
                with WORKSPACE_LOCK, relate.connect(str(self.workspace)) as conn, transaction(conn):
                    watch_fee(conn, **payload)
                    fees = current_fees(conn, payload["audit"])
                self.send_json({"fees": fees})
                return
            if self.path == "/api/candidates/decision":
                required = {"id", "decision", "reviewer", "reason", "supersedes"}
                if not isinstance(payload, dict) or (set(payload) - {"source_checked"}) != required or not all(isinstance(payload[k], str) for k in required) or type(payload.get("source_checked", False)) is not bool:
                    raise ValueError("Invalid decision fields.")
                if payload["decision"] not in ("accept", "reject"):
                    raise ValueError("Choose accept or reject.")
                with WORKSPACE_LOCK, relate.connect(str(self.workspace)) as conn, transaction(conn):
                    result = decide(conn, payload["id"], payload["decision"] == "accept",
                                    payload["reviewer"], payload["reason"], payload["supersedes"] or None,
                                    source_checked=payload.get("source_checked", False))
                self.send_json(result)
                return
            if not isinstance(payload, dict) or set(payload) != {"origin", "target", "persona"}:
                raise ValueError("Provide origin, target, and persona.")
            if not all(isinstance(value, str) for value in payload.values()):
                raise ValueError("Review choices must be strings.")
            with WORKSPACE_LOCK, relate.connect(str(self.workspace)) as conn:
                with transaction(conn):
                    key, _ = record(conn, **payload)
                revisions = history(conn, key)
            self.send_json({"id": key, "revisions": revisions}, 201)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, 400)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--workspace", type=Path, default=WORKSPACE)
    args = parser.parse_args()
    if not args.workspace.exists():
        initialize(args.workspace)
    root = Path(__file__).resolve().parent.parent / "dist"
    handler = functools.partial(Handler, directory=str(root), workspace=args.workspace)
    print(f"http://127.0.0.1:{args.port}/#/switch", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), handler).serve_forever()
