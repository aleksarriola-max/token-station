"""Versioned audit workspace and transactional publication intake."""
from contextlib import contextmanager
from datetime import UTC, date, datetime
from functools import lru_cache
from hashlib import sha256
import json
import os
import re
from pathlib import Path
import shutil
import tempfile
from urllib.parse import urlsplit

import relate

from dependencies import LINKS
from queries import DB_PATH
from switch_audit import FUNDS, audit_on

WORKSPACE = Path(DB_PATH).with_name("audit-workspace.rl")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


@lru_cache(maxsize=1)
def rules_fingerprint():
    names = ("review.py", "switch_audit.py", "dependencies.py")
    return digest({name: Path(__file__).with_name(name).read_text(encoding="utf-8") for name in names})


def read(conn, query, **params):
    return [row.to_dict() for row in conn.execute(query, params).fetchall()]


@contextmanager
def transaction(conn):
    conn.autocommit = False
    try:
        yield
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True


def audit_id(origin, target, persona):
    return digest([origin, target, persona])


def calculate(conn, origin, target, persona):
    result = audit_on(conn, origin, target, persona)
    # Track all portfolios we inspect, including a root with no documented holdings.
    # A later publication can establish a path that did not exist at audit time.
    funds = read(conn, """
        MATCH p=(root:Fund)-[:INVESTS_IN*0..4]->(f:Fund)
        WHERE root.id IN [$origin, $target]
          AND all(r IN relationships(p) WHERE r.validUntil IS NULL)
        RETURN DISTINCT f.id AS id
        """, origin=origin, target=target)
    watch = sorted({origin, target, *(row["id"] for row in funds)})
    positions = read(conn, """
        MATCH (f:Fund)-[r:INVESTS_IN]->(u:Fund)
        WHERE f.id IN $watch AND r.validUntil IS NULL
        RETURN f.id AS fund, u.id AS underlying, r.asOf AS date,
               r.source AS source, r.weightBps AS weight_bps
        ORDER BY fund, underlying, date
        """, watch=watch)
    result["portfolio_positions"] = positions
    auditors = read(conn, """
        MATCH (f:Fund)-[r:AUDITED_BY]->(a:Auditor)
        WHERE f.id IN $watch AND r.finding IS NOT NULL AND r.status='confirmed'
        RETURN f.id AS fund, a.name AS name, r.asOf AS date, r.source AS source, r.finding AS finding
        ORDER BY fund, date, name, finding
        """, watch=watch)
    if auditors:
        result["reviewed_auditors"] = auditors
    schedules = read(conn, """
        MATCH (f:Fund)-[:HAS_REVIEWED_SCHEDULE]->(p:ReviewedRegulatorySchedule)
        WHERE f.id IN $watch AND p.supersededAt IS NULL
        RETURN f.id AS fund, p.evidence AS evidence, p.approvedBy AS reviewer, p.rationale AS rationale,
               p.approvedAt AS approved_at ORDER BY fund, p.asOf DESC, p.id
        """, watch=watch)
    if schedules:
        result["reviewed_schedules"] = [{**row, "evidence": json.loads(row["evidence"])} for row in schedules]
    # Stable ordering prevents changes in physical graph row order from creating revisions.
    for key in ("terms", "minimums", "redemption", "tax_rules"):
        result[key].sort(key=canonical)
    for key in ("custody", "access"):
        result[key]["evidence"].sort(key=canonical)
    return result, watch


def evidence_fingerprints(result):
    return {category: digest(value) for category, value in result.items()
            if category not in ("origin", "target")}


def record(conn, origin, target, persona, publication=None):
    result, watched = calculate(conn, origin, target, persona)
    key = audit_id(origin, target, persona)
    state = digest(result)
    rows = read(conn, "MATCH (a:SwitchAudit {id:$id}) RETURN a.head AS head, a.state AS state, a.sequence AS seq", id=key)
    previous = rows[0] if rows else {}
    if previous.get("state") == state:
        return key, False

    revision = (previous.get("seq") or 0) + 1
    version = f"{key}:{revision}"
    read(conn, """
        MERGE (a:SwitchAudit {id:$id})
        SET a.origin=$origin, a.target=$target, a.persona=$persona,
            a.head=$version, a.state=$state, a.sequence=$sequence
        CREATE (a)-[:HAS_REVISION]->(:AuditRevision {id:$version, sequence:$sequence,
            result:$result, publication:$publication, recordedAt:$recorded, rulesSha256:$rules, evidenceSha256:$evidence})
        """, id=key, origin=origin, target=target, persona=persona, version=version,
        state=state, sequence=revision, result=canonical(result), publication=publication,
        recorded=datetime.now(UTC).isoformat(), rules=rules_fingerprint(),
        evidence=canonical(evidence_fingerprints(result)))
    if previous:
        read(conn, """
            MATCH (new:AuditRevision {id:$new}), (old:AuditRevision {id:$old})
            CREATE (new)-[:SUPERSEDES]->(old)
            """, new=version, old=previous["head"])
    for fund in watched:
        read(conn, """
            MATCH (v:AuditRevision {id:$version}), (f:Fund {id:$fund})
            CREATE (v)-[:WATCHES_PORTFOLIO]->(f)
            """, version=version, fund=fund)
    for item in result["portfolio_positions"]:
        read(conn, """
            MATCH (v:AuditRevision {id:$version})
            MERGE (p:TrackedPosition {fund:$fund, underlying:$underlying})
            MERGE (v)-[:WATCHES_POSITION]->(p)
            """, version=version, fund=item["fund"], underlying=item["underlying"])
    for category, payload in result.items():
        if category in ("origin", "target"):
            continue
        facts = payload if isinstance(payload, list) else [payload]
        for fact in facts:
            read(conn, """
                MATCH (v:AuditRevision {id:$version})
                MERGE (e:AuditEvidence {id:$evidence})
                SET e.category=$category, e.payload=$payload
                MERGE (v)-[:USED_EVIDENCE]->(e)
                """, version=version, evidence=digest([category, fact]), category=category, payload=canonical(fact))
    return key, True


def validate(publication):
    if not isinstance(publication, dict):
        raise ValueError("Publication must be an object.")
    origin = publication.get("fund")
    if origin not in FUNDS:
        raise ValueError("Unknown fund.")
    as_of = publication.get("as_of")
    if not isinstance(as_of, str) or date.fromisoformat(as_of).isoformat() != as_of:
        raise ValueError("Use an ISO publication date.")
    source = publication.get("source")
    if not isinstance(source, str):
        raise ValueError("A source URL is required.")
    url = urlsplit(source)
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("Provide a public HTTPS source.")
    coverage = publication.get("coverage")
    if coverage not in ("partial", "complete_tracked"):
        raise ValueError("Declare partial or complete tracked coverage.")
    positions = publication.get("positions")
    if not isinstance(positions, dict) or any(
        fund not in FUNDS or fund == origin or type(weight) is not int or not 0 <= weight <= 10000
        for fund, weight in positions.items()
    ) or sum(positions.values()) > 10000:
        raise ValueError("Use unique tracked funds and integer basis points totaling at most 10000.")
    if coverage == "partial" and not positions:
        raise ValueError("A partial publication must contain an observation.")
    return {"fund": origin, "as_of": as_of, "source": source, "coverage": coverage, "positions": positions}


def publication_impact(conn, pub):
    """Find saved audits that approval would evaluate against this publication."""
    fund = pub["fund"]
    previous_rows = read(conn, """
        MATCH (:Fund {id:$fund})-[r:INVESTS_IN]->(u:Fund) WHERE r.validUntil IS NULL
        RETURN DISTINCT u.id AS underlying
        """, fund=fund)
    existing = {row["underlying"] for row in previous_rows}
    observed = set(pub["positions"])
    fresh = {u for u, weight in pub["positions"].items() if weight > 0} - existing
    changed = existing if pub["coverage"] == "complete_tracked" else existing & observed
    return read(conn, """
        MATCH (a:SwitchAudit)-[:HAS_REVISION]->(v:AuditRevision)
              -[:WATCHES_PORTFOLIO]->(:Fund {id:$fund})
        WHERE a.head = v.id AND ($discovery OR
            EXISTS { MATCH (v)-[:WATCHES_POSITION]->(p:TrackedPosition {fund:$fund})
                     WHERE p.underlying IN $changed } OR
            ($legacy AND NOT EXISTS { MATCH (v)-[:WATCHES_POSITION]->() }))
        RETURN DISTINCT a.id AS id, a.origin AS origin, a.target AS target, a.persona AS persona
        ORDER BY id
        """, fund=fund, discovery=bool(fresh), changed=sorted(changed), legacy=bool(changed))


def validate_issuer_capture(capture, publication):
    if capture is None:
        return
    locator = {"ousg": "Portfolio Overview", "ustb": "Holdings"}.get(publication["fund"]) if publication else None
    if (not isinstance(capture, dict) or locator is None
        or capture.get("source") != publication["source"]
        or not isinstance(capture.get("body_sha256"), str)
        or not re.fullmatch(r"[0-9a-f]{64}", capture["body_sha256"])
        or type(capture.get("body_bytes")) is not int or capture["body_bytes"] <= 0
        or capture.get("locator") != locator):
        raise ValueError("Invalid issuer capture metadata.")
    try:
        captured_at = datetime.fromisoformat(capture["captured_at"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Invalid issuer capture time.") from error
    if captured_at.utcoffset() is None or captured_at.astimezone(UTC).date().isoformat() < publication["as_of"]:
        raise ValueError("Issuer capture time must include an offset and cover the publication cutoff.")


def apply_on(conn, publication):
    pub = validate(publication)
    fund, as_of = pub["fund"], pub["as_of"]
    capture = publication.get("issuer_capture")
    validate_issuer_capture(capture, pub)
    supersedes = publication.get("supersedes")
    identifier = digest([pub, supersedes]) if supersedes else digest(pub)
    if read(conn, "MATCH (p:PortfolioPublication {id:$id}) RETURN p.id", id=identifier):
        return {"publication": identifier, "replayed": True, "evaluated": [], "revised": []}
    last = read(conn, """
        MATCH (p:PortfolioPublication {fund:$fund}) RETURN max(p.asOf) AS latest
        """, fund=fund)[0]["latest"]
    if supersedes:
        current = read(conn, """
            MATCH (p:PortfolioPublication {id:$previous, fund:$fund, asOf:$date})
            WHERE p.replacedBy IS NULL RETURN p.id AS id
            """, previous=supersedes, fund=fund, date=as_of)
        if not current or last != as_of:
            raise ValueError("Correction must identify the active publication at the latest cutoff.")
    elif last is not None and as_of <= last:
        raise ValueError("Publication must be newer than the last accepted snapshot.")
    impacted = publication_impact(conn, pub)
    read(conn, """
        CREATE (p:PortfolioPublication {id:$id, fund:$fund, asOf:$date, payload:$payload, issuerCapture:$capture})
        MERGE (s:Source {url:$source, date:$date})
        MERGE (p)-[:CITES]->(s)
        """, id=identifier, fund=fund, date=as_of, payload=canonical(pub), source=pub["source"],
         capture=canonical(capture) if capture is not None else None)
    if supersedes:
        read(conn, """
            MATCH (p:PortfolioPublication {id:$new}), (old:PortfolioPublication {id:$old})
            CREATE (p)-[:SUPERSEDES]->(old) SET old.replacedBy=$new
            """, new=identifier, old=supersedes)
    read(conn, """
        MATCH (:Fund {id:$fund})-[r:INVESTS_IN]->(u:Fund)
        WHERE r.validUntil IS NULL AND ($complete OR u.id IN $observed)
        SET r.validUntil=$date
        """, fund=fund, complete=pub["coverage"] == "complete_tracked",
        observed=list(pub["positions"]), date=as_of)
    for underlying, weight in pub["positions"].items():
        if weight == 0:
            continue
        read(conn, """
            MATCH (f:Fund {id:$fund}), (u:Fund {id:$underlying})
            CREATE (f)-[:INVESTS_IN {status:'confirmed', asOf:$date, source:$source,
                weightBps:$weight, publication:$publication}]->(u)
            """, fund=fund, underlying=underlying, publication=identifier,
            date=as_of, source=pub["source"], weight=weight)
    evaluate_limits(conn, pub, identifier)
    revised = []
    for audit in impacted:
        key, changed = record(conn, audit["origin"], audit["target"], audit["persona"], identifier)
        if changed:
            revised.append(key)
    return {"publication": identifier, "replayed": False,
            "evaluated": [audit["id"] for audit in impacted], "revised": revised}


def sync_publications(conn, publications):
    changes = []
    for publication in publications:
        outcome = apply_on(conn, publication)
        if not outcome["replayed"]:
            changes.append({"fund": publication["fund"], "date": publication["as_of"],
                            "source": publication["source"], "revised": outcome["revised"]})
    coverage = read(conn, "MATCH (p:PortfolioPublication) RETURN p.fund AS fund, max(p.asOf) AS date ORDER BY fund")
    return {"changes": changes, "coverage": coverage, "audits": list_audits(conn)}


def curated_publications(positions=None):
    if positions is None:
        positions = json.loads(LINKS.read_text(encoding="utf-8"))["positions"]
    groups = {}
    for item in positions:
        key = (item["origin"], item["as_of"], item["source"])
        groups.setdefault(key, {})[item["underlying"]] = item["weight_bps"]
    return [{"fund": fund, "as_of": as_of, "source": source,
             "coverage": "partial", "positions": holdings}
            for (fund, as_of, source), holdings in sorted(groups.items())]


def initialize(path, *, bootstrap_latest=True):
    path = Path(path)
    if path.exists():
        raise FileExistsError(path)
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temp = Path(directory) / "workspace.rl"
        shutil.copyfile(DB_PATH, temp)
        with relate.connect(str(temp)) as conn:
            with transaction(conn):
                read(conn, "MATCH ()-[r:INVESTS_IN]->() DELETE r")
                publications = curated_publications()
                imported_funds = set()
                for pub in publications:
                    if bootstrap_latest or pub["fund"] not in imported_funds:
                        apply_on(conn, pub)
                        imported_funds.add(pub["fund"])
            conn.flush()
        lock = path.with_suffix(".init-lock")
        with lock.open("x"):
            pass
        try:
            if path.exists():
                raise FileExistsError(path)
            os.replace(temp, path)
        finally:
            lock.unlink()


def history(conn, key):
    rows = read(conn, """
        MATCH (a:SwitchAudit {id:$id})-[:HAS_REVISION]->(v:AuditRevision)
        OPTIONAL MATCH (p:PortfolioPublication {id:v.publication})
        RETURN a.persona AS persona, v.id AS id, v.sequence AS sequence,
               v.publication AS publication, v.recordedAt AS recorded_at, v.rulesSha256 AS rules_sha256,
               v.evidenceSha256 AS evidence_sha256, p.payload AS trigger, p.issuerCapture AS issuer_capture, v.result AS result ORDER BY sequence DESC
        """, id=key)
    return [{**row, "result": json.loads(row["result"]),
             "evidence_sha256": json.loads(row["evidence_sha256"]) if row["evidence_sha256"] else None,
             "trigger": json.loads(row["trigger"]) if row["trigger"] else None,
             "issuer_capture": json.loads(row["issuer_capture"]) if row["issuer_capture"] else None} for row in rows]


def set_limit(conn, audit, bps):
    revisions = history(conn, audit)
    if not revisions or type(bps) is not int or not 0 <= bps <= 10000:
        raise ValueError("Choose an audit and a limit from 0 to 100 percent.")
    result = revisions[0]["result"]
    weight = next((p["weight_bps"] for p in result["portfolio_positions"]
                   if p["fund"] == result["target"] and p["underlying"] == result["origin"]), None)
    pubs = read(conn, "MATCH (p:PortfolioPublication {fund:$fund}) WHERE p.replacedBy IS NULL RETURN p.id AS id, p.payload AS payload ORDER BY p.asOf DESC LIMIT 1", fund=result["target"])
    if pubs:
        weight = json.loads(pubs[0]["payload"])["positions"].get(result["origin"])
    read(conn, """
        MATCH (a:SwitchAudit {id:$id})
        SET a.limitBps=$bps, a.lastWeight=$weight, a.lastWeightPublication=$publication,
            a.exposureEventSequence=coalesce(a.exposureEventSequence, 0) + 1
        CREATE (a)-[:HAS_EXPOSURE_EVENT]->(:ExposureEvent {sequence:a.exposureEventSequence,
            kind:'limit', maximum:$bps, weight:$weight, publication:$publication, auditRevision:a.sequence})
        """, id=audit, bps=bps, weight=weight, publication=pubs[0]["id"] if pubs else None)
    return {"audits": list_audits(conn)}


def save_policy_watch(conn, origin, target, persona, maximum):
    if type(maximum) is not int or not 0 <= maximum <= 10000:
        raise ValueError("Choose an exposure limit from 0 to 100 percent.")
    key, _ = record(conn, origin, target, persona)
    saved = read(conn, "MATCH (a:SwitchAudit {id:$key}) RETURN a.limitBps AS maximum", key=key)
    if saved[0]["maximum"] != maximum:
        set_limit(conn, key, maximum)
    return {"id": key, "revisions": history(conn, key)}


def evaluate_limits(conn, pub, identifier):
    rules = read(conn, "MATCH (a:SwitchAudit {target:$fund}) WHERE a.limitBps IS NOT NULL RETURN a.id AS id, a.origin AS underlying, a.limitBps AS maximum, a.lastWeight AS prior", fund=pub["fund"])
    for rule in rules:
        weight = pub["positions"].get(rule["underlying"])
        prior, maximum = rule["prior"], rule["maximum"]
        if prior is not None and weight is not None and prior <= maximum < weight:
            read(conn, """
                MATCH (a:SwitchAudit {id:$audit}), (p:PortfolioPublication {id:$pub})
                CREATE (a)-[:HAS_ALERT]->(e:ExposureAlert {prior:$prior, weight:$weight, maximum:$maximum})
                CREATE (e)-[:TRIGGERED_BY]->(p)
                """, audit=rule["id"], pub=identifier, prior=prior, weight=weight, maximum=maximum)
        read(conn, """
            MATCH (a:SwitchAudit {id:$id})
            SET a.lastWeight=$weight, a.lastWeightPublication=$publication,
                a.exposureEventSequence=coalesce(a.exposureEventSequence, 0) + 1
            CREATE (a)-[:HAS_EXPOSURE_EVENT]->(:ExposureEvent {sequence:a.exposureEventSequence,
                kind:'publication', maximum:$maximum, weight:$weight, publication:$publication,
                prior:$prior})
            """, id=rule["id"], weight=weight, publication=identifier, prior=prior, maximum=maximum)


def list_audits(conn):
    audits = read(conn, """
        MATCH (a:SwitchAudit) RETURN a.id AS id, a.origin AS origin, a.target AS target,
            a.persona AS persona, a.limitBps AS limitBps, a.lastWeight AS weight, a.lastWeightPublication AS weightPublication, a.sequence AS revisions ORDER BY revisions DESC, origin, target
        """)

    alerts = read(conn, """
        MATCH (a:SwitchAudit)-[:HAS_ALERT]->(e:ExposureAlert)-[:TRIGGERED_BY]->(p:PortfolioPublication)
        RETURN a.id AS audit, e.prior AS prior, e.weight AS weight, e.maximum AS maximum,
               p.id AS publication, p.payload AS payload ORDER BY p.asOf DESC
        """)
    by_id = {a["id"]: a for a in audits}
    for alert in alerts:
        pub = json.loads(alert.pop("payload"))
        by_id[alert.pop("audit")].setdefault("alerts", []).append(dict(alert, date=pub["as_of"], source=pub["source"]))
    return audits

def compare_destinations(conn, key):
    rules = read(conn, "MATCH (a:SwitchAudit {id:$key}) RETURN a.origin AS origin, a.persona AS persona, a.limitBps AS maximum", key=key)
    if not rules or rules[0]["maximum"] is None or rules[0]["origin"] != "buidl":
        raise ValueError("Save a BUIDL exposure limit for this audit first.")
    return compare_policy(conn, **rules[0])


def compare_policy(conn, origin, persona, maximum):
    if origin not in FUNDS or type(maximum) is not int or not 0 <= maximum <= 10000:
        raise ValueError("Choose a tracked holding and an exposure limit from 0 to 100 percent.")
    rows = []
    for target in FUNDS:
        if target == origin:
            continue
        audit = audit_on(conn, origin, target, persona)
        positions = read(conn, """
            MATCH (:Fund {id:$target})-[r:INVESTS_IN]->(:Fund {id:$origin})
            WHERE r.validUntil IS NULL AND r.status='confirmed'
            RETURN r.weightBps AS weight, r.source AS source, r.asOf AS date ORDER BY date DESC
            """, target=target, origin=origin)
        position = positions[0] if positions else None
        pubs = read(conn, "MATCH (p:PortfolioPublication {fund:$fund}) WHERE p.replacedBy IS NULL RETURN p.payload AS payload ORDER BY p.asOf DESC LIMIT 1", fund=target)
        if pubs:
            pub = json.loads(pubs[0]["payload"])
            position = {"weight": pub["positions"].get(origin), "source": pub["source"], "date": pub["as_of"]}
        if position and not (position["source"] and position["date"]):
            position = None
        rows.append({"target": target, "position": position, "access": audit["access"],
                     "minimums": audit["minimums"], "custody": audit["custody"]})
    return {"origin": origin, "persona": persona, "maximum": maximum, "rows": rows}


EVIDENCE = (
    {"id": "ondo-portfolio", "fund": "ousg", "kind": "portfolio", "source": "https://ondo.finance/ousg",
     "date": "2026-12-09", "underlying": "buidl", "weight": 3341,
     "summary": "Ondo's dated OUSG portfolio identifies BUIDL and reports its portfolio weight."},
    {"id": "superstate-fees", "fund": "ustb", "kind": "fees",
     "source": "https://docs.superstate.com/investors/tokenized-funds/ustb/income-fees-and-yield",
     "date": None, "weight": None,
     "summary": "Superstate's USTB fee and yield documentation covers fees and income."},
    {"id": "superstate-ustb-holdings-2026-12-07", "fund": "ustb", "kind": "portfolio",
     "source": "https://superstate.com/assets/ustb", "date": "2026-12-07", "weight": None,
     "summary": "Superstate's dated USTB holdings table lists Treasury bills and does not report a BUIDL weight."},
)


def dated_position(doc):
    weight, cutoff, source = doc.get("weight"), doc.get("date"), doc.get("source")
    if type(weight) is not int or not 0 <= weight <= 10000 or not isinstance(cutoff, str) or not isinstance(source, str):
        return False
    try:
        url = urlsplit(source)
        return date.fromisoformat(cutoff).isoformat() == cutoff and url.scheme == "https" and bool(url.hostname) and not url.username and not url.password
    except ValueError:
        return False


def investigate_exposure(conn, target, documents=EVIDENCE):
    if target not in ("ustb", "ousg"):
        raise ValueError("Choose USTB or OUSG.")
    reviewed = read(conn, """
        MATCH (target:Fund {id:$target}), (holding:Fund {id:'buidl'})
        UNWIND $documents AS doc
        MATCH (subject:Fund {id:doc.fund})
        RETURN doc.id AS id,
            CASE WHEN subject.id <> target.id THEN 'different_fund'
                 WHEN doc.kind <> 'portfolio' THEN 'wrong_document_type'
                 WHEN doc.underlying IS NOT NULL AND doc.underlying <> holding.id THEN 'different_holding'
                 WHEN doc.underlying IS NULL OR NOT doc.dated_position THEN 'insufficient_disclosure'
                 ELSE 'supports_weight' END AS reason
        ORDER BY id
        """, target=target, documents=[{**doc, "dated_position": dated_position(doc)} for doc in documents])
    by_id = {doc["id"]: doc for doc in documents}
    findings = [{**by_id[row["id"]], "reason": row["reason"]} for row in reviewed]
    supported = [item for item in findings if item["reason"] == "supports_weight"]
    weights_by_date = {}
    for item in supported:
        weights_by_date.setdefault(item["date"], set()).add(item["weight"])
    conflict = any(len(weights) > 1 for weights in weights_by_date.values())
    return {"findings": findings, "status": "conflict" if conflict else
            "supported" if supported else "unverified"}


def monitored_ustb_evidence(monitor):
    state = monitor.get("verified") if monitor else None
    if not state:
        return None
    observation = state["evidence"]
    source, cutoff, weight, fingerprint = (observation[key] for key in ("source", "as_of", "buidl_weight_bps", "table_sha256"))
    if (observation["fund"] != "ustb" or source != "https://superstate.com/assets/ustb" or
            date.fromisoformat(cutoff).isoformat() != cutoff or len(fingerprint) != 64 or
            any(character not in "0123456789abcdef" for character in fingerprint) or
            (weight is not None and (type(weight) is not int or not 0 <= weight <= 10000))):
        raise ValueError("Invalid monitored USTB evidence.")
    summary = ("Superstate's monitored holdings table does not report a BUIDL weight." if weight is None else
               f"Superstate's monitored holdings table reports {weight // 100}.{weight % 100:02d}% in BUIDL. Review is required to update the comparison.")
    capture = observation.get("capture")
    validate_issuer_capture(capture, observation)
    return {"id": "superstate-ustb-monitor-" + fingerprint, "fund": "ustb", "kind": "portfolio",
            "source": source, "date": cutoff, "underlying": "buidl" if weight is not None else None,
            "weight": weight, "summary": summary,
            "table_sha256": fingerprint, **({"issuer_capture": capture} if capture else {})}


def exposure_investigation(conn, audit_id, *, save=False, monitor=None):
    """Review the same evidence gap across sessions using the audit as its owner."""
    audits = read(conn, """
        MATCH (a:SwitchAudit {id:$audit})
        WHERE a.origin='buidl' AND a.limitBps IS NOT NULL
        RETURN a.id AS id, a.limitBps AS maximum
        """, audit=audit_id)
    if not audits:
        raise ValueError("Save a BUIDL exposure limit before opening an investigation.")

    observed = monitored_ustb_evidence(monitor)
    key = digest([audit_id, "ustb", "buidl"])
    saved = read(conn, """
        MATCH (:SwitchAudit {id:$audit})-[:HAS_INVESTIGATION]->(i:ExposureInvestigation {id:$id})
        RETURN i.result AS result, coalesce(i.revision, 0) AS revision
        """, audit=audit_id, id=key)
    saved_result = json.loads(saved[0]["result"]) if saved else None
    if observed and saved_result:
        prior = next((item for item in saved_result["findings"]
                      if item.get("table_sha256") == observed["table_sha256"] and item.get("issuer_capture")), None)
        if prior:
            observed["issuer_capture"] = prior["issuer_capture"]
    sources = EVIDENCE if not observed else (*EVIDENCE, observed)
    result = investigate_exposure(conn, "ustb", sources)
    version = saved[0]["revision"] if saved else 0
    current = result if observed or saved_result is None else saved_result
    if save and (current != saved_result or version == 0):
        read(conn, """
            MATCH (a:SwitchAudit {id:$audit}), (f:Fund {id:'ustb'}), (u:Fund {id:'buidl'})
            MERGE (i:ExposureInvestigation {id:$id})
            MERGE (a)-[:HAS_INVESTIGATION]->(i)
            MERGE (i)-[:INVESTIGATES_DESTINATION]->(f)
            MERGE (i)-[:INVESTIGATES_HOLDING]->(u)
            """, audit=audit_id, id=key)
        versions = []
        if saved_result is not None and version == 0:
            versions.append((saved_result, None))
        if current != saved_result:
            versions.append((current, datetime.now(UTC).isoformat()))
        for offset, (snapshot, saved_at) in enumerate(versions, 1):
            sequence = version + offset
            read(conn, """
                MATCH (i:ExposureInvestigation {id:$id})
                CREATE (i)-[:HAS_INVESTIGATION_REVISION]->(:InvestigationRevision {
                    sequence:$sequence, payload:$payload, fingerprint:$fingerprint, savedAt:$at})
                SET i.revision=$sequence, i.result=$payload
                """, id=key, sequence=sequence, payload=canonical(snapshot), fingerprint=digest(snapshot), at=saved_at)
        saved_result = current
    submissions = read(conn, """
        MATCH (:SwitchAudit {id:$audit})-[:HAS_INVESTIGATION]->(:ExposureInvestigation {id:$id})
              -[:SUBMITTED_EVIDENCE]->(c:Candidate)
        RETURN c.id AS id, c.status AS status, c.source AS source, c.reason AS reason, c.locator AS locator, c.excerpt AS excerpt,
               c.reviewer AS reviewer, c.decidedAt AS decided_at, c.sourceChecked AS source_checked ORDER BY id
        """, audit=audit_id, id=key)
    versions = read(conn, """
        MATCH (:ExposureInvestigation {id:$id})-[:HAS_INVESTIGATION_REVISION]->(v:InvestigationRevision)
        RETURN v.sequence AS sequence, v.savedAt AS saved_at, v.fingerprint AS sha256, v.payload AS result
        ORDER BY sequence
        """, id=key)
    return {**current, "submissions": submissions, "saved": saved_result is not None,
            "needs_save": current != saved_result or not versions, "maximum": audits[0]["maximum"],
            "revisions": [{**version, "result": json.loads(version["result"])} for version in versions],
            **({"monitor_status": monitor.get("attempt", {}).get("status")} if monitor else {})}


def audit_packet(conn, key):
    """Export a consistent snapshot of one audit and its saved investigation."""
    audit = next((item for item in list_audits(conn) if item["id"] == key), None)
    if audit is None:
        raise ValueError("Audit not found.")
    investigation = None
    if audit["origin"] == "buidl" and audit["limitBps"] is not None:
        item = exposure_investigation(conn, key)
        if item["saved"]:
            investigation = item
    dependencies = read(conn, """
        MATCH (:SwitchAudit {id:$id})-[:HAS_REVISION]->(:AuditRevision)-[:WATCHES_PORTFOLIO]->(f:Fund)
        RETURN DISTINCT f.id AS id
        """, id=key)
    funds = {audit["origin"], audit["target"], *(entry["id"] for entry in dependencies)}
    findings = [finding for finding in provider_findings(conn) if finding["fund"] in funds]
    exposure_events = read(conn, """
        MATCH (:SwitchAudit {id:$id})-[:HAS_EXPOSURE_EVENT]->(e:ExposureEvent)
        OPTIONAL MATCH (p:PortfolioPublication {id:e.publication})
        RETURN e.sequence AS sequence, e.kind AS kind, e.maximum AS maximum, e.weight AS weight,
               e.prior AS prior, e.publication AS publication, p.payload AS disclosure,
               e.auditRevision AS audit_revision ORDER BY sequence
        """, id=key)
    for event in exposure_events:
        event["disclosure"] = json.loads(event["disclosure"]) if event["disclosure"] else None
    approvals = read(conn, """
        MATCH (:SwitchAudit {id:$id})-[:HAS_REVISION]->(v:AuditRevision)
        MATCH (p:PortfolioPublication {id:v.publication})-[:VERIFIED_FROM]->(c:Candidate {status:'accepted'})
        RETURN v.sequence AS sequence, p.id AS publication, c.id AS candidate, c.reviewer AS reviewer,
               c.reason AS reason, c.decidedAt AS decided_at, c.sourceChecked AS source_checked
        ORDER BY sequence, candidate
        """, id=key)
    payload = {"schema": 1, "audit": audit, "revisions": history(conn, key), "investigation": investigation,
               "provider_findings": findings, "exposure_events": exposure_events, "publication_approvals": approvals}
    return {"payload": payload, "sha256": digest(payload)}


def sync_provider_findings(conn, documents):
    """Keep issuer corrections as local findings, separate from accepted fund facts."""
    hosts = {"benji": "www.franklintempleton.com", "ousg": "reports.adviserinfo.sec.gov"}
    for fund, host in hosts.items():
        source = documents.get(fund, {})
        candidates = list(source.get("changes", []))
        verified = source.get("verified")
        if verified:
            evidence = verified["evidence"]
            known = read(conn, """
                MATCH (:Fund {id:$fund})-[r:AUDITED_BY]->(a:Auditor)
                WHERE r.status='confirmed' AND a.name=$name AND r.asOf=$date
                RETURN a.name AS name
                """, fund=fund, name=evidence["value"], date=evidence["as_of"])
            if not known and not any(item["current"].get("sha256") == verified["sha256"] or
                                     item["id"] == verified["sha256"] for item in candidates):
                candidates.append({"id": verified["sha256"], "previous": None, "current": verified,
                                   "changed": ["audit_evidence_gap"], "at": verified["checked_at"]})
        for item in candidates:
            evidence = item["current"]["evidence"]
            previous = item["previous"]
            if any(row["fund"] != fund or row["role"] != "auditor" or
                   urlsplit(row["url"]).scheme != "https" or urlsplit(row["url"]).netloc != host
                   for row in ([evidence, previous["evidence"]] if previous else [evidence])):
                raise ValueError("Provider change does not match the expected issuer, fund and role.")
            key = digest([fund, item["id"]])
            read(conn, """
                MATCH (f:Fund {id:$fund})
                MERGE (n:ProviderDocumentFinding {id:$id})
                ON CREATE SET n.status='pending', n.evidence=$payload
                MERGE (f)-[:HAS_PROVIDER_FINDING]->(n)
                """, fund=fund, id=key, payload=canonical(item))


def provider_findings(conn):
    rows = read(conn, """
        MATCH (f:Fund)-[:HAS_PROVIDER_FINDING]->(n:ProviderDocumentFinding)
        RETURN f.id AS fund, n.id AS id, n.status AS status, n.reason AS reason, n.reviewedAt AS reviewed_at, n.evidence AS evidence,
               n.approvedBy AS approved_by, n.approvedAt AS approved_at, n.approvalReason AS approval_reason,
               n.withdrawnBy AS withdrawn_by, n.withdrawalReason AS withdrawal_reason, n.withdrawnAt AS withdrawn_at
        ORDER BY fund, id
        """)
    return [{**row, "evidence": json.loads(row["evidence"])} for row in rows]


def acknowledge_provider_finding(conn, key, reason):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("Enter a review note of up to 500 characters.")
    rows = read(conn, """
        MATCH (n:ProviderDocumentFinding {id:$id, status:'pending'})
        SET n.status='reviewed', n.reason=$reason, n.reviewedAt=$now
        RETURN n.id AS id
        """, id=key, reason=reason.strip(), now=datetime.now(UTC).isoformat())
    if not rows:
        raise ValueError("Only pending provider findings can be reviewed.")
    return provider_findings(conn)


def approve_provider_finding(conn, key, reviewer, reason):
    """Promote a reviewed auditor disclosure as a dated relationship."""
    if not all(isinstance(value, str) and 0 < len(value.strip()) <= limit
               for value, limit in ((reviewer, 120), (reason, 500))):
        raise ValueError("Enter an approver name and approval rationale.")
    rows = read(conn, """
        MATCH (f:Fund)-[:HAS_PROVIDER_FINDING]->(n:ProviderDocumentFinding {id:$id})
        RETURN f.id AS fund, n.status AS status, n.evidence AS evidence
        """, id=key)
    if not rows or rows[0]["status"] not in ("reviewed", "approved"):
        raise ValueError("Review the original document before approving the finding.")
    row = rows[0]
    if row["status"] == "approved":
        return {"findings": provider_findings(conn), "revised": [], "replayed": True}
    evidence = json.loads(row["evidence"])["current"]["evidence"]
    name, cutoff, source = (evidence[field] for field in ("value", "as_of", "url"))
    if not name.strip() or date.fromisoformat(cutoff).isoformat() != cutoff:
        raise ValueError("A named auditor and dated disclosure are required.")
    conflicts = read(conn, """
        MATCH (:Fund {id:$fund})-[r:AUDITED_BY]->(a:Auditor)
        WHERE r.status='confirmed' AND r.asOf=$cutoff AND a.name <> $name
        RETURN a.name AS name
        """, fund=row["fund"], cutoff=cutoff, name=name)
    if conflicts:
        raise ValueError("Conflicting auditor evidence at this cutoff must be resolved first.")
    read(conn, """
        MATCH (f:Fund {id:$fund})-[:HAS_PROVIDER_FINDING]->(n:ProviderDocumentFinding {id:$id})
        MERGE (a:Auditor {name:$name})
        MERGE (f)-[r:AUDITED_BY {finding:$id}]->(a)
        SET r.asOf=$cutoff, r.source=$source, r.status='confirmed',
            n.status='approved', n.approvedBy=$reviewer, n.approvalReason=$reason, n.approvedAt=$now
        """, fund=row["fund"], id=key, name=name, cutoff=cutoff, source=source, reviewer=reviewer.strip(),
         reason=reason.strip(), now=datetime.now(UTC).isoformat())
    revised = revise_provider_audits(conn, row["fund"])
    return {"findings": provider_findings(conn), "revised": revised, "replayed": False}


def revise_provider_audits(conn, fund):
    audits = read(conn, """
        MATCH (a:SwitchAudit)-[:HAS_REVISION]->(r:AuditRevision)-[:WATCHES_PORTFOLIO]->(:Fund {id:$fund})
        WHERE a.head=r.id
        RETURN DISTINCT a.origin AS origin, a.target AS target, a.persona AS persona
        """, fund=fund)
    revised = []
    for audit in audits:
        audit_key, changed = record(conn, audit["origin"], audit["target"], audit["persona"])
        if changed:
            revised.append(audit_key)
    return revised


def withdraw_provider_finding(conn, key, reviewer, reason):
    if not all(isinstance(value, str) and 0 < len(value.strip()) <= limit
               for value, limit in ((reviewer, 120), (reason, 500))):
        raise ValueError("Enter a reviewer name and withdrawal rationale.")
    rows = read(conn, """
        MATCH (f:Fund)-[:HAS_PROVIDER_FINDING]->(n:ProviderDocumentFinding {id:$id})
        RETURN f.id AS fund, n.status AS status
        """, id=key)
    if not rows or rows[0]["status"] not in ("approved", "withdrawn"):
        raise ValueError("Only approved auditor evidence can be withdrawn.")
    if rows[0]["status"] == "withdrawn":
        return {"findings": provider_findings(conn), "revised": [], "replayed": True}
    row = rows[0]
    edges = read(conn, """
        MATCH (f:Fund {id:$fund})-[r:AUDITED_BY {finding:$id}]->(:Auditor)
        MATCH (n:ProviderDocumentFinding {id:$id})
        SET r.status='withdrawn', n.status='withdrawn', n.withdrawnBy=$reviewer,
            n.withdrawalReason=$reason, n.withdrawnAt=$now
        RETURN f.id AS fund
        """, fund=row["fund"], id=key, reviewer=reviewer.strip(), reason=reason.strip(),
         now=datetime.now(UTC).isoformat())
    if not edges:
        raise ValueError("The approved auditor relationship could not be located.")
    revised = revise_provider_audits(conn, row["fund"])
    return {"findings": provider_findings(conn), "revised": revised, "replayed": False}


def approve_regulatory_schedule(conn, filing, reviewer, reason, checked, replaces=None):
    """Attach an explicitly reviewed EDGAR schedule without changing underlying weights."""
    if checked is not True:
        raise ValueError("Confirm that the filed schedule and cutoff were checked.")
    if not all(isinstance(value, str) and 0 < len(value.strip()) <= limit
               for value, limit in ((reviewer, 120), (reason, 500))):
        raise ValueError("Enter an approver name and a review rationale.")
    accession, checksum = filing["accession"], filing["sha256"]
    if (filing["fund"] != "benji" or filing["series"] != "S000067043" or
            len(checksum) != 64 or any(char not in "0123456789abcdef" for char in checksum)):
        raise ValueError("Unexpected filing identity.")
    cutoff = date.fromisoformat(filing["as_of"]).isoformat()
    schedule = filing.get("portfolio_schedule")
    if not schedule or schedule["rows"] <= 0 or schedule["incomplete_rows"]:
        raise ValueError("Only a complete reported schedule can be approved.")
    key = digest(["edgar", accession, checksum])
    existing = read(conn, """
        MATCH (:Fund {id:'benji'})-[:HAS_REVIEWED_SCHEDULE]->(p:ReviewedRegulatorySchedule {asOf:$date})
        RETURN p.id AS id, p.evidence AS evidence, p.supersededAt AS superseded_at
        """, date=cutoff)
    if any(row["id"] == key for row in existing):
        return {"revised": [], "replayed": True}
    active = [row for row in existing if row["superseded_at"] is None]
    if len(active) > 1:
        raise ValueError("More than one approved filing is active for this cutoff.")
    if active:
        previous = json.loads(active[0]["evidence"])["accession"]
        if filing.get("form") != "N-MFP3/A" or replaces != previous or accession == previous:
            raise ValueError(f"Only an SEC amendment explicitly naming {previous} can replace this cutoff.")
    elif replaces:
        raise ValueError("There is no active approved filing to replace for this cutoff.")
    now = datetime.now(UTC).isoformat()
    values = dict(id=key, date=cutoff, evidence=canonical(filing), reviewer=reviewer.strip(),
                  reason=reason.strip(), at=now)
    if active:
        read(conn, """
            MATCH (f:Fund {id:'benji'})-[:HAS_REVIEWED_SCHEDULE]->(previous:ReviewedRegulatorySchedule {id:$prior})
            CREATE (f)-[:HAS_REVIEWED_SCHEDULE]->(p:ReviewedRegulatorySchedule {
                id:$id, asOf:$date, evidence:$evidence, approvedBy:$reviewer, rationale:$reason, approvedAt:$at})
            SET previous.supersededAt=$at
            CREATE (p)-[:SUPERSEDES_SCHEDULE]->(previous)
            """, prior=active[0]["id"], **values)
    else:
        read(conn, """
            MATCH (f:Fund {id:'benji'})
            CREATE (f)-[:HAS_REVIEWED_SCHEDULE]->(:ReviewedRegulatorySchedule {
                id:$id, asOf:$date, evidence:$evidence, approvedBy:$reviewer, rationale:$reason, approvedAt:$at})
            """, **values)
    return {"revised": revise_provider_audits(conn, "benji"), "replayed": False}
