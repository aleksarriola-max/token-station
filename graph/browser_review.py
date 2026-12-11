"""Run the same review operations against Relate's browser connection."""
import json
import re
from js import reviewDb, ousgReplay
from pathlib import Path
import review
from queries import q_change
from review import history, list_audits, record
from fee_watch import current_fees, watch_fee
from candidates import pending, decide, stage, stage_monitored_ustb, stage_ustb_evidence


class Row(dict):
    def to_dict(self):
        return dict(self)


class Rows(list):
    @property
    def data(self):
        return self

    def fetchall(self):
        return self


class Connection:
    def __init__(self, database=reviewDb):
        self.database = database

    def execute(self, statement, params=None):
        value = json.loads(self.database.execute(statement, json.dumps(params or {})))
        if value["error"]:
            raise ValueError(value["error"])
        return Rows(Row(r) for r in value["rows"])


def restore_workspace(database, backup_json):
    from review_backup import restore_backup

    try:
        return {"restored": restore_backup(Connection(database), json.loads(backup_json))}
    except json.JSONDecodeError:
        return {"error": "This file is not a valid JSON backup."}
    except ValueError as error:
        return {"error": str(error)}
    except (KeyError, TypeError):
        return {"error": "This backup does not contain a valid workspace."}


def dispatch(method, path, args):
    conn = Connection()
    if path == "/api/market-change" and method == "POST" and not ousgReplay:
        fund = args["fund"]
        if fund not in review.FUNDS:
            raise ValueError("Unknown fund.")
        for row in args["observations"]:
            if row["product_id"] == fund:
                conn.execute("""
                    MATCH (f:Fund {id:$fund})
                    MERGE (f)-[:HAS_METRIC]->(:Metric {name:$name, value:$value, asOf:$date, source:$source})
                    """, {"fund": fund, "name": row["metric"], "value": row["value"],
                           "date": row["fetched_at"][:10], "source": row["source_url"]})
        return q_change(conn, fund)
    if path == "/api/issuer-impact" and method == "GET" and not ousgReplay:
        publication = review.validate(args["publication"])
        if publication["fund"] != "ousg":
            raise ValueError("Expected an OUSG issuer publication.")
        return {"audits": review.publication_impact(conn, publication)}
    if path == "/api/regulatory-schedule/approve" and method == "POST":
        return review.approve_regulatory_schedule(conn, args["filing"], args["reviewer"], args["reason"], args.get("checked"), args.get("replaces"))
    if path == "/api/provider-findings/sync" and method == "POST":
        review.sync_provider_findings(conn, args["providerDocuments"])
        return {"findings": review.provider_findings(conn)}
    if path == "/api/provider-findings/withdraw" and method == "POST":
        return review.withdraw_provider_finding(conn, args["id"], args["reviewer"], args["reason"])
    if path == "/api/provider-findings/approve" and method == "POST":
        return review.approve_provider_finding(conn, args["id"], args["reviewer"], args["reason"])
    if path == "/api/provider-findings/review" and method == "POST":
        return {"findings": review.acknowledge_provider_finding(conn, args["id"], args["reason"])}
    if path == "/api/publications/check" and method == "POST":
        review.sync_provider_findings(conn, args.get("providerDocuments", {}))
        return review.sync_publications(conn, review.curated_publications(args["positions"]) + args.get("approved", []))
    if ousgReplay and method == "POST" and path in ("/example/detect", "/example/prepare"):
        review.LINKS = Path("/home/pyodide/positions.json")
        pub = next(p for p in review.curated_publications()
                   if p["fund"] == "ousg" and p["as_of"] == "2026-12-09")
        if pub["fund"] != "ousg" or pub["source"] != "https://ondo.finance/ousg":
            raise ValueError("Expected official OUSG publication.")
        rows = ["fund,as_of,underlying,weight_percent"]
        for fund, bps in sorted(pub["positions"].items()):
            rows.append(f"ousg,{pub['as_of']},{fund},{bps // 100}.{bps % 100:02d}")
        candidate = stage(conn, "\n".join(rows), pub["source"])
        if path == "/example/detect":
            return candidate
        key, _ = record(conn, "buidl", "ousg", "us_qualified_purchaser")
        record(conn, "benji", "ustb", "us_qualified_purchaser")
        if next(a for a in list_audits(conn) if a["id"] == key)["limitBps"] is None:
            review.set_limit(conn, key, 3200)
        return {"revisions": history(conn, key), "audits": list_audits(conn), "candidate": candidate}
    if ousgReplay and method == "POST" and path in ("/example/open", "/example/apply"):
        key, _ = record(conn, "buidl", "ousg", "us_qualified_purchaser")
        record(conn, "benji", "ustb", "us_qualified_purchaser")
        change = None
        if path == "/example/apply":
            review.LINKS = Path("/home/pyodide/positions.json")
            publication = next(p for p in review.curated_publications()
                               if p["fund"] == "ousg" and p["as_of"] == "2026-12-09")
            change = review.apply_on(conn, publication)
        return {"revisions": history(conn, key), "change": change, "audits": list_audits(conn)}
    if path == "/api/reviews" and method == "GET":
        return {"audits": list_audits(conn)}
    if method == "GET" and re.fullmatch(r"/api/reviews/[0-9a-f]{64}", path):
        return {"revisions": history(conn, path.split("/")[-1])}
    if path == "/api/reviews" and method == "POST":
        key, _ = record(conn, args["origin"], args["target"], args["persona"])
        return {"id": key, "revisions": history(conn, key)}
    if path == "/api/exposure-limit" and method == "POST":
        return review.set_limit(conn, args["audit"], args["bps"])
    if path == "/api/audit-packet" and method == "GET":
        return review.audit_packet(conn, args["audit"])
    if path == "/api/investigate/evidence" and method == "POST":
        return stage_ustb_evidence(conn, **args)
    if path == "/api/investigate/monitored" and method == "POST" and not ousgReplay:
        return stage_monitored_ustb(conn, args["audit"], args["fingerprint"], args.get("monitor"))
    if path == "/api/investigate" and method in ("GET", "POST"):
        return review.exposure_investigation(conn, args["audit"], save=method == "POST", monitor=args.get("monitor"))
    if path == "/api/destinations" and method == "GET":
        return review.compare_destinations(conn, args["audit"])
    if path == "/api/research-policy" and method == "GET" and not ousgReplay:
        return review.compare_policy(conn, args["origin"], args["persona"], int(args["maximum"]))
    if path == "/api/research-policy" and method == "POST" and not ousgReplay:
        return review.save_policy_watch(conn, **args)
    if path == "/api/fees" and method == "GET":
        return {"fees": current_fees(conn, args["audit"])}
    if path == "/api/fees/watch" and method == "POST":
        watch_fee(conn, **args)
        return {"fees": current_fees(conn, args["audit"])}
    if path == "/api/candidates" and method == "GET":
        return {"candidates": pending(conn)}
    if path == "/api/candidates/decision" and method == "POST":
        if args.get("decision") not in ("accept", "reject"):
            raise ValueError("Choose accept or reject.")
        return decide(conn, args["id"], args["decision"] == "accept", args["reviewer"],
                      args["reason"], args["supersedes"] or None, source_checked=args.get("source_checked", False),
                      monitor=args.get("monitor"))
    raise ValueError("Unknown review operation")
