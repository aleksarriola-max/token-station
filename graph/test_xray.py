"""Ledger test on a temp copy: record a claim, change a fact, recheck must flag STALE; unchanged claims stay FRESH."""
import os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import relate, queries as Q, xray

tmp = os.path.join(tempfile.mkdtemp(), "t.rl")
shutil.copy(Q.DB_PATH, tmp)
g = relate.Database(tmp)
xray.record(g, "The Bank of New York Mellon")
xray.record(g, "Credit Agricole CIB SA")
assert all(r["status"] == "FRESH" for r in xray.recheck(g)), "fresh right after recording"
g.execute("MATCH (f:Fund {id:'usyc'}) SET f.aum_usd = 2500000000")  # simulate a newer AUM snapshot
rows = {r["id"]: r for r in xray.recheck(g)}
res = {cid: row["status"] for cid, row in rows.items()}
bny = rows["blast:The Bank of New York Mellon"]
changes = {c["input"]: c for c in bny["changes"]}
assert changes["dependent:usyc"]["after"]["aum_usd"] == 2500000000, changes
assert changes["dependent:usyc"]["before"]["aum_usd"] != 2500000000, changes
assert changes["total_aum_usd"]["after"] - changes["total_aum_usd"]["before"] == (
    changes["dependent:usyc"]["after"]["aum_usd"] - changes["dependent:usyc"]["before"]["aum_usd"]
), changes
assert res["blast:The Bank of New York Mellon"] == "STALE", res
assert res["blast:Credit Agricole CIB SA"] == "FRESH", res
about = g.execute("MATCH (c:Claim)-[:ABOUT]->(f:Fund {id:'usyc'}) RETURN c.id AS id").data
assert [a["id"] for a in about] == ["blast:The Bank of New York Mellon"], about
print("ok: stale detection and claim->fund traversal work", res)
