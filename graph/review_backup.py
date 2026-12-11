"""Export and restore a personal Relate graph in an isolated workspace."""
import re

from review import audit_packet, digest, list_audits, read
from verify_audit_packet import replay_exposure_events

KEY = "stationRestoreKey"


def audit_checksums(conn, *, validate=False):
    checksums = {}
    for item in list_audits(conn):
        key = item["id"]
        packet = audit_packet(conn, key)
        if validate:
            replay_exposure_events(packet)
        checksums[key] = packet["sha256"]
    return checksums


def export_backup(conn):
    nodes = read(conn, "MATCH (n) RETURN id(n) AS k, labels(n) AS labels, properties(n) AS props ORDER BY k")
    edges = read(conn, """
        MATCH (a)-[r]->(b)
        RETURN id(a) AS a, id(b) AS b, type(r) AS kind, properties(r) AS props ORDER BY a,b,kind
        """)
    audits = audit_checksums(conn)
    payload = {"schema": 1, "nodes": nodes, "edges": edges, "audits": audits}
    return {"payload": payload, "sha256": digest(payload)}


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", value):
        raise ValueError("Invalid backup graph identifier.")
    return value


def restore_backup(conn, backup):
    """Restore into an empty graph inside the caller's transaction."""
    if read(conn, "MATCH (n) RETURN 1 AS found LIMIT 1"):
        raise ValueError("Backup restore requires an empty workspace.")
    payload = backup["payload"]
    if payload["schema"] != 1 or digest(payload) != backup["sha256"]:
        raise ValueError("Backup version or checksum does not match.")
    nodes, edges = payload["nodes"], payload["edges"]
    keys = set()
    for node in nodes:
        key = node["k"]
        if type(key) is not int or key in keys or KEY in node["props"]:
            raise ValueError("Invalid or repeated backup node.")
        keys.add(key)
        labels = "".join(":" + identifier(label) for label in node["labels"])
        read(conn, f"CREATE (n{labels}) SET n = $props, n.{KEY} = $key",
             props=node["props"], key=key)
    for edge in edges:
        if type(edge["a"]) is not int or type(edge["b"]) is not int or not {edge["a"], edge["b"]} <= keys:
            raise ValueError("Backup edge refers to an unknown node.")
        kind = identifier(edge["kind"])
        read(conn, f"MATCH (a {{{KEY}:$a}}), (b {{{KEY}:$b}}) CREATE (a)-[r:{kind}]->(b) SET r = $props",
             a=edge["a"], b=edge["b"], props=edge["props"])
    read(conn, f"MATCH (n) REMOVE n.{KEY}")
    if audit_checksums(conn, validate=True) != payload["audits"]:
        raise ValueError("Restored audit history differs from the backup.")
    node_count = read(conn, "MATCH (n) RETURN count(n) AS total")[0]["total"]
    edge_count = read(conn, "MATCH ()-[r]->() RETURN count(r) AS total")[0]["total"]
    if (node_count, edge_count) != (len(nodes), len(edges)):
        raise ValueError("Restored graph counts differ from the backup.")
    if not read(conn, "MATCH (:BrowserSeed {version:1}) RETURN 1 AS found LIMIT 1"):
        raise ValueError("Backup lacks the browser workspace seed.")
    return {"audits": len(payload["audits"]), "nodes": len(nodes), "edges": len(edges)}
