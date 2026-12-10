"""Run the same review operations against Relate's browser connection."""
import json
import re
from js import reviewDb
from review import history, list_audits, record
from fee_watch import current_fees, watch_fee
from candidates import pending, decide


class Row(dict):
    def to_dict(self):
        return dict(self)


class Rows(list):
    def fetchall(self):
        return self


class Connection:
    def execute(self, statement, params=None):
        value = json.loads(reviewDb.execute(statement, json.dumps(params or {})))
        if value["error"]:
            raise ValueError(value["error"])
        return Rows(Row(r) for r in value["rows"])


def dispatch(method, path, args):
    conn = Connection()
    if path == "/api/reviews" and method == "GET":
        return {"audits": list_audits(conn)}
    if method == "GET" and re.fullmatch(r"/api/reviews/[0-9a-f]{64}", path):
        return {"revisions": history(conn, path.split("/")[-1])}
    if path == "/api/reviews" and method == "POST":
        key, _ = record(conn, args["origin"], args["target"], args["persona"])
        return {"id": key, "revisions": history(conn, key)}
    if path == "/api/fees" and method == "GET":
        return {"fees": current_fees(conn, args["audit"])}
    if path == "/api/fees/watch" and method == "POST":
        watch_fee(conn, **args)
        return {"fees": current_fees(conn, args["audit"])}
    if path == "/api/candidates" and method == "GET":
        return {"candidates": pending(conn)}
    if path == "/api/candidates/decision" and method == "POST":
        return decide(conn, args["id"], args["decision"] == "accept", args["reviewer"],
                      args["reason"], args["supersedes"] or None)
    raise ValueError("Unknown review operation")
