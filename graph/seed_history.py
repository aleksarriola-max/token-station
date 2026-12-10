"""Carry reviewed bindings and operational provenance into a fresh seed store."""
from collections import defaultdict
import json
import re

OPERATIONS = {"Answer", "Claim", "Finding", "Proposal", "Question", "Run", "Task"}
ROLE_EDGES = {"auditor": "AUDITED_BY", "custodian": "CUSTODIED_BY"}
KEYS = {
    "Source": ("url", "date"),
    "Metric": ("name", "asOf", "source", "provider", "value"),
    "FeeTier": ("kind", "source", "asOf", "appliesTo", "ratePct", "status", "unit"),
    "Eligibility": ("who",),
    "RedemptionWindow": ("fundId",),
    "ArchivedGraphRecord": ("identity",),
}


def identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError(f"unsupported stored graph identifier: {value}")
    return value


def graph_records(g):
    nodes = {row["n"].id: row["n"] for row in g.execute("MATCH (n) RETURN n").data}
    edges = [row["r"] for row in g.execute("MATCH ()-[r]->() RETURN r").data]
    return nodes, edges


def identities(nodes, edges):
    owners = {e.end_node: nodes[e.start_node].properties["id"] for e in edges
              if e.type in {"HAS_METRIC", "CHARGES"}}
    keys = {}
    for node in nodes.values():
        labels = tuple(sorted(node.labels))
        props = node.properties
        fields = KEYS.get(labels[0], ("id",) if "id" in props else ("name",))
        values = tuple(props.get(key) for key in fields)
        keys[node.id] = (labels, owners.get(node.id), values)
    return keys


def reviewed_bindings(nodes, edges):
    """Retain only reviewed provider facts that still have both active edges."""
    outgoing = defaultdict(list)
    for edge in edges:
        outgoing[edge.start_node].append(edge)
    bindings = {}
    for node in nodes.values():
        if "Proposal" not in node.labels or node.properties.get("status") != "promoted":
            continue
        payload = json.loads(node.properties["payload"])
        role = payload["role"]
        if role not in ROLE_EDGES:
            raise ValueError(f"unsupported reviewed provider role: {role}")
        links = outgoing[node.id]
        funds = [edge.end_node for edge in links if edge.type == "FOR"
                 and nodes[edge.end_node].properties.get("id") == payload["fund"]]
        sources = [edge.end_node for edge in links if edge.type == "FROM"
                   and nodes[edge.end_node].properties.get("url") == payload["url"]
                   and nodes[edge.end_node].properties.get("date") == payload["as_of"]]
        if not funds or not sources:
            continue
        [fund], [source] = funds, sources
        fact, provider = [], []
        for edge in outgoing[fund]:
            props = edge.properties
            if props.get("status") != "confirmed" or props.get("asOf") != payload["as_of"]:
                continue
            if edge.type == "HAS_FACT" and edge.end_node == source and props.get("field") == role:
                fact.append(edge)
            if (edge.type == ROLE_EDGES[role] and props.get("source") == payload["url"]
                    and props.get("scope") == payload["scope"]
                    and nodes[edge.end_node].properties.get("name") == payload["value"]):
                provider.append(edge)
        if not fact or not provider:
            continue
        [fact], [provider] = fact, provider
        period_only = role == "auditor"
        bindings[fact.id] = {"provider": payload["value"], "scope": payload["scope"],
                             "periodOnly": period_only}
        bindings[provider.id] = {"periodOnly": period_only}
    return bindings


def restore_history(old, new) -> None:
    old_nodes, old_edges = graph_records(old)
    new_nodes, new_edges = graph_records(new)
    keys = identities(old_nodes, old_edges)
    index = {key: ident for ident, key in identities(new_nodes, new_edges).items()}
    operations = {node.id for node in old_nodes.values() if OPERATIONS.intersection(node.labels)}
    reviewed = reviewed_bindings(old_nodes, old_edges)
    retained = [edge for edge in old_edges if edge.id in reviewed
                or edge.start_node in operations or edge.end_node in operations]
    provider_ids = {e.end_node for e in retained if e.id in reviewed and e.type in ROLE_EDGES.values()}
    needed = operations | {node.id for node in old_nodes.values() if "Source" in node.labels}
    needed.update(ident for edge in retained for ident in (edge.start_node, edge.end_node))

    mapped = {}
    for ident in sorted(needed):
        node = old_nodes[ident]
        label, props = node.labels, node.properties
        existing = index.get(keys[ident])
        if existing is not None and ident not in operations:
            if "Source" in label:
                new.execute("MATCH (n) WHERE id(n)=$id SET n += $props",
                            {"id": existing, "props": props})
            mapped[ident] = existing
            continue
        if ident not in operations | provider_ids and not set(label) & {"Source", "ArchivedGraphRecord"}:
            label = ("ArchivedGraphRecord",)
            props = {"identity": json.dumps(keys[ident]), "originalLabels": list(node.labels),
                     "originalProperties": json.dumps(props, sort_keys=True)}
        labels = ":".join(identifier(value) for value in label)
        [inserted] = new.execute(f"CREATE (n:{labels}) SET n=$props RETURN id(n) AS id",
                                 {"props": props}).data
        mapped[ident] = inserted["id"]

    for edge in retained:
        kind = identifier(edge.type)
        props = edge.properties | reviewed.get(edge.id, {})
        params = {"start": mapped[edge.start_node], "end": mapped[edge.end_node], "props": props}
        prefix = "MATCH (a),(b) WHERE id(a)=$start AND id(b)=$end "
        if edge.id in reviewed:
            field = "{field:$field}" if kind == "HAS_FACT" else "{source:$source,asOf:$asOf}"
            new.execute(prefix + f"MERGE (a)-[r:{kind} {field}]->(b) SET r += $props", params | props)
        else:
            new.execute(prefix + f"CREATE (a)-[r:{kind}]->(b) SET r=$props", params)
