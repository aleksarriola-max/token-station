"""Versioned public fee observations. Private amounts never enter this store."""
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from review import digest, read


def watch_fee(conn, audit, fund, scope):
    rows = read(conn, """
        MATCH (a:SwitchAudit {id:$audit}), (f:Fund {id:$fund})-[:CHARGES]->(t:FeeTier {kind:'fee_pct'})
        WHERE (a.origin=$fund OR a.target=$fund) AND t.appliesTo=$scope AND t.status='confirmed'
        RETURN t.ratePct AS rate, t.source AS source, t.asOf AS date
        """, audit=audit, fund=fund, scope=scope)
    if len(rows) != 1:
        raise ValueError("Choose a unique confirmed fee tier for this audit.")
    key = digest([fund, scope])
    read(conn, """
        MATCH (a:SwitchAudit {id:$audit})
        MERGE (t:TrackedFee {id:$key, fund:$fund, scope:$scope})
        MERGE (a)-[:WATCHES_FEE]->(t)
        """, audit=audit, key=key, fund=fund, scope=scope)
    versions = read(conn, "MATCH (:TrackedFee {id:$key})-[:HAS_FEE_VERSION]->(v) RETURN v.id AS id", key=key)
    if not versions:
        row = rows[0]
        update_fee(conn, fund, scope, str(row["rate"]), row["date"], row["source"], initial=True)
    return key


def update_fee(conn, fund, scope, rate, as_of, source, *, initial=False):
    try:
        percent = Decimal(rate)
    except InvalidOperation as exc:
        raise ValueError("Invalid fee percentage.") from exc
    if not percent.is_finite() or not 0 <= percent <= 100:
        raise ValueError("Invalid fee percentage.")
    if date.fromisoformat(as_of).isoformat() != as_of or urlsplit(source).scheme != "https" or not urlsplit(source).hostname:
        raise ValueError("A dated HTTPS observation is required.")
    rate = format(percent.normalize(), "f")
    key = digest([fund, scope])
    version = digest([key, rate, as_of, source])
    current = read(conn, "MATCH (t:TrackedFee {id:$key}) RETURN t.head AS head, t.asOf AS date", key=key)
    if not current:
        raise ValueError("Unknown fee subscription.")
    if read(conn, "MATCH (v:FeeVersion {id:$id}) RETURN v.id AS id", id=version):
        return {"version": version, "replayed": True, "affected": []}
    old = current[0]
    if old["date"] and as_of <= old["date"]:
        raise ValueError("The observation must be newer than the active fee version.")
    read(conn, """
        MATCH (t:TrackedFee {id:$key}) SET t.head=$version, t.asOf=$date
        CREATE (t)-[:HAS_FEE_VERSION]->(:FeeVersion {id:$version, rate:$rate, asOf:$date, source:$source})
        """, key=key, version=version, date=as_of, rate=rate, source=source)
    if old["head"]:
        read(conn, """
            MATCH (v:FeeVersion {id:$new}), (p:FeeVersion {id:$old})
            CREATE (v)-[:SUPERSEDES]->(p)
            """, new=version, old=old["head"])
    affected = [] if initial else read(conn, """
        MATCH (a:SwitchAudit)-[:WATCHES_FEE]->(:TrackedFee {id:$key})
        RETURN DISTINCT a.id AS id ORDER BY id
        """, key=key)
    return {"version": version, "replayed": False, "affected": [r["id"] for r in affected]}


def current_fees(conn, audit):
    return read(conn, """
        MATCH (:SwitchAudit {id:$audit})-[:WATCHES_FEE]->(t:TrackedFee)-[:HAS_FEE_VERSION]->(v:FeeVersion)
        WHERE t.head=v.id
        RETURN t.fund AS fund, t.scope AS scope, v.rate AS rate, v.source AS source, v.asOf AS date,
               v.id AS version ORDER BY fund, scope
        """, audit=audit)
