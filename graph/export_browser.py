"""Export the initial browser review workspace from the native Relate store."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import relate
from review import initialize, read

def export(name, latest):
    with TemporaryDirectory() as directory:
        path = Path(directory) / "workspace.rl"
        initialize(path, bootstrap_latest=latest)
        with relate.connect(str(path), read_only=True) as conn:
            nodes = read(conn, "MATCH (n) RETURN id(n) AS k, labels(n) AS labels, properties(n) AS props ORDER BY k")
            edges = read(conn, "MATCH (a)-[r]->(b) RETURN id(a) AS a,id(b) AS b,type(r) AS kind,properties(r) AS props ORDER BY a,b,kind")
    target = Path(__file__).resolve().parents[1] / "public" / name
    target.write_text(json.dumps({"nodes": nodes, "edges": edges}, separators=(",", ":")), encoding="utf8")


if __name__ == "__main__":
    export("review-seed.json", True)
    export("ousg-october.json", False)
