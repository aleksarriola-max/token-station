"""Compare keyword-only acceptance with Relate evidence checks on labeled cases."""
import argparse
from datetime import date
import json
import platform
from pathlib import Path
from tempfile import TemporaryDirectory
from statistics import median, quantiles
from time import perf_counter
from urllib.parse import urlsplit

import relate
from review import EVIDENCE, apply_on, calculate, curated_publications, history, initialize, investigate_exposure, record, transaction


def metadata_status(documents):
    weights_by_date = {}
    for doc in documents:
        if (doc["fund"], doc["kind"], doc.get("underlying")) != ("ustb", "portfolio", "buidl"):
            continue
        weight, cutoff, source = doc["weight"], doc["date"], doc["source"]
        try:
            valid_date = date.fromisoformat(cutoff).isoformat() == cutoff
            url = urlsplit(source)
        except (TypeError, ValueError):
            continue
        if valid_date and url.scheme == "https" and url.hostname and not url.username and not url.password and type(weight) is int and 0 <= weight <= 10000:
            weights_by_date.setdefault(cutoff, set()).add(weight)
    return ("conflict" if any(len(weights) > 1 for weights in weights_by_date.values())
            else "supported" if weights_by_date else "unverified")


def run(rounds, scale):
    documents = {document["id"]: document for document in EVIDENCE}
    issuer, fees = documents["ondo-portfolio"], documents["superstate-fees"]
    position = dict(issuer, id="synthetic-ustb", fund="ustb", summary="USTB discloses the BUIDL position weight.")
    cases = [
        ("published corpus", EVIDENCE, "unverified"),
        ("synthetic dated position", [position], "supported"),
        ("synthetic undated position", [dict(position, date=None)], "unverified"),
        ("synthetic conflicting weights", [position, dict(position, id="conflict", weight=900)], "conflict"),
        ("synthetic distinct cutoffs", [position, dict(position, id="older", date="2026-10-05", weight=900)], "supported"),
        ("synthetic partial disclosure", [dict(position, weight=None)], "unverified"),
        ("synthetic wrong holding", [dict(position, underlying="benji")], "unverified"),
        ("synthetic unidentified holding", [dict(position, underlying=None)], "unverified"),
        ("synthetic invalid date", [dict(position, date="2026-02-30")], "unverified"),
        ("synthetic out-of-range weight", [dict(position, weight=10001)], "unverified"),
        ("synthetic explicit zero", [dict(position, weight=0)], "supported"),
    ]
    distractors = [dict(issuer, id=f"other-fund-{index}") for index in range(scale)]
    with relate.connect(":memory:") as conn:
        conn.execute("CREATE (:Fund {id:'ustb'}), (:Fund {id:'ousg'}), (:Fund {id:'buidl'})")
        timings = []
        outcomes = []
        keyword_correct = metadata_correct = relate_correct = 0
        for label, corpus, expected in cases:
            docs = list(corpus) + distractors
            keyword = "supported" if any("buidl" in doc["summary"].lower() for doc in docs) else "unverified"
            for _ in range(rounds):
                started = perf_counter()
                result = investigate_exposure(conn, "ustb", docs)
                timings.append(1000 * (perf_counter() - started))
            actual = result["status"]
            keyword_correct += keyword == expected
            metadata = metadata_status(docs)
            metadata_correct += metadata == expected
            relate_correct += actual == expected
            outcomes.append({"case": label, "expected": expected, "keyword": keyword, "metadata": metadata, "relate": actual})
            print(f"{label}: expected={expected}, keyword={keyword}, metadata={metadata}, relate={actual}")
        print(f"Keyword {keyword_correct}/{len(cases)}; metadata {metadata_correct}/{len(cases)}; Relate {relate_correct}/{len(cases)}")
        print(f"Relate native query and evidence assembly: median {median(timings):.2f} ms, "
              f"p95 {quantiles(timings, n=20, method='inclusive')[18]:.2f} ms, {len(timings)} samples.")
        if relate_correct != len(cases) or metadata_correct != len(cases):
            raise SystemExit(1)
        return {"cases": outcomes, "distractors": scale, "samples": len(timings),
                "median_ms": median(timings), "p95_ms": quantiles(timings, n=20, method="inclusive")[18]}


def benchmark_correction():
    from itertools import permutations, product
    from switch_audit import FUNDS, PERSONAS

    with TemporaryDirectory() as directory:
        path = Path(directory) / "benchmark.rl"
        initialize(path, bootstrap_latest=False)
        with relate.connect(str(path)) as conn, transaction(conn):
            cases = list(product(permutations(FUNDS, 2), PERSONAS))
            audits = {record(conn, *pair, persona)[0]: (*pair, persona) for pair, persona in cases}
            latest = next(p for p in curated_publications() if p["fund"] == "ousg" and p["as_of"] == "2026-12-09")
            first = apply_on(conn, latest)
            before = {key: history(conn, key)[0]["result"] for key in audits}
            correction = {**latest, "supersedes": first["publication"],
                          "positions": {**latest["positions"], "buidl": 3300}}
            started = perf_counter()
            result = apply_on(conn, correction)
            selective_ms = (perf_counter() - started) * 1000
            def recompute(keys):
                return {key for key in keys if calculate(conn, *audits[key])[0] != before[key]}

            selected_keys = result["evaluated"]
            samples = {"selected": [], "exhaustive": []}
            workloads = [("selected", selected_keys), ("exhaustive", audits)]
            for iteration in range(6):
                for mode, keys in (workloads if iteration % 2 == 0 else reversed(workloads)):
                    started = perf_counter()
                    observed = recompute(keys)
                    samples[mode].append((perf_counter() - started) * 1000)
                    if mode == "exhaustive":
                        exhaustive = observed
                    elif observed != set(result["revised"]):
                        raise ValueError("Read-only recomputation disagrees with saved revisions")
            selected_read_ms = median(samples["selected"])
            exhaustive_ms = median(samples["exhaustive"])
            actual = set(result["revised"])
            false_positives = len(actual - exhaustive)
            missed = len(exhaustive - actual)
            replay = apply_on(conn, correction)
            print(f"Correction: {len(audits)} saved audits, {len(result['evaluated'])} selectively evaluated, "
                  f"{len(actual)} revised, {false_positives} extra, {missed} missed.")
            print(f"Selective ingestion and revisions: {selective_ms:.2f} ms.")
            print(f"Read-only recomputation median: selected {selected_read_ms:.2f} ms, exhaustive {exhaustive_ms:.2f} ms (6 runs each).")
            if false_positives or missed or replay["revised"] or not replay["replayed"]:
                raise SystemExit(1)
            return {"audits": len(audits), "evaluated": len(result["evaluated"]), "revised": len(actual),
                    "extra": false_positives, "missed": missed, "replayed": replay["replayed"],
                    "ingest_and_revision_ms": selective_ms, "selected_read_ms": selected_read_ms,
                    "exhaustive_read_ms": exhaustive_ms, "read_samples_per_mode": len(samples["selected"])}


def benchmark_correction_writes():
    """Apply the same correction to identical stores, varying only audit selection."""
    from itertools import permutations, product
    from shutil import copyfile
    from unittest.mock import patch

    from review import digest, list_audits
    from switch_audit import FUNDS, PERSONAS

    with TemporaryDirectory() as directory:
        seed = Path(directory) / "seed.rl"
        initialize(seed, bootstrap_latest=False)
        with relate.connect(str(seed)) as conn:
            with transaction(conn):
                for pair, persona in product(permutations(FUNDS, 2), PERSONAS):
                    record(conn, *pair, persona)
                latest = next(p for p in curated_publications()
                              if p["fund"] == "ousg" and p["as_of"] == "2026-12-09")
                first = apply_on(conn, latest)
                all_audits = list_audits(conn)
            conn.flush()

        correction = {**latest, "supersedes": first["publication"],
                      "positions": {**latest["positions"], "buidl": 3300}}
        samples = {"selected": [], "exhaustive": []}
        expected = None
        for iteration in range(6):
            modes = ("selected", "exhaustive") if iteration % 2 == 0 else ("exhaustive", "selected")
            for mode in modes:
                path = Path(directory) / f"{iteration}-{mode}.rl"
                copyfile(seed, path)
                with relate.connect(str(path)) as conn:
                    started = perf_counter()
                    with transaction(conn):
                        if mode == "exhaustive":
                            with patch("review.publication_impact", return_value=all_audits):
                                result = apply_on(conn, correction)
                        else:
                            result = apply_on(conn, correction)
                    conn.flush()
                    samples[mode].append((perf_counter() - started) * 1000)
                    saved = {audit["id"]: history(conn, audit["id"])[0]["result"] for audit in all_audits}
                outcome = (sorted(result["revised"]), digest(saved))
                if expected is None:
                    expected = outcome
                elif outcome != expected:
                    raise ValueError("Selected and exhaustive writes produced different audit outcomes")
        print(f"Correction with commit and flush: selected {median(samples['selected']):.2f} ms, "
              f"exhaustive {median(samples['exhaustive']):.2f} ms (6 runs each).")
        return {"selected_median_ms": median(samples["selected"]),
                "exhaustive_median_ms": median(samples["exhaustive"]),
                "samples_ms": samples, "revised": len(expected[0]), "final_state_sha256": expected[1]}


def benchmark_provider_lifecycle():
    from itertools import permutations, product
    from switch_audit import FUNDS, PERSONAS
    from review import (acknowledge_provider_finding, approve_provider_finding, provider_findings,
                        sync_provider_findings, withdraw_provider_finding)

    with TemporaryDirectory() as directory:
        path = Path(directory) / "provider-benchmark.rl"
        initialize(path, bootstrap_latest=False)
        with relate.connect(str(path)) as conn, transaction(conn):
            audits = {record(conn, *pair, persona)[0]: (*pair, persona)
                      for pair, persona in product(permutations(FUNDS, 2), PERSONAS)}
            document = {"fund": "benji", "role": "auditor", "value": "Synthetic Auditor",
                        "as_of": "2026-03-31", "url": "https://www.franklintempleton.com/"}
            sync_provider_findings(conn, {"benji": {"verified": {"evidence": document,
                                   "sha256": "synthetic-provider-benchmark", "checked_at": "2026-12-11"}}})
            finding, = provider_findings(conn)
            key = finding["id"]
            acknowledge_provider_finding(conn, key, "Synthetic source checked")
            steps = [
                ("approve", approve_provider_finding),
                ("withdraw", withdraw_provider_finding),
            ]
            results = []
            for action, operation in steps:
                before = {audit: history(conn, audit)[0] for audit in audits}
                started = perf_counter()
                observed = operation(conn, key, "Benchmark", "Synthetic lifecycle")
                elapsed = (perf_counter() - started) * 1000
                expected = {audit for audit, args in audits.items() if calculate(conn, *args)[0] != before[audit]["result"]}
                revised = set(observed["revised"])
                if revised != expected or not revised:
                    raise ValueError(f"{action} did not revise exactly the expected audits")
                for audit in revised:
                    latest, previous, *_ = history(conn, audit)
                    if previous != before[audit] or latest["sequence"] != previous["sequence"] + 1:
                        raise ValueError(f"{action} did not preserve the previous revision")
                replay = operation(conn, key, "Benchmark", "Synthetic retry")
                if not replay["replayed"] or replay["revised"]:
                    raise ValueError(f"{action} was not idempotent")
                results.append({"action": action, "expected": len(expected), "revised": len(revised),
                                "extra": len(revised - expected), "missed": len(expected - revised), "ms": elapsed})
                print(f"Provider {action}: {len(revised)}/{len(audits)} audits revised, zero extra or missed.")
            return {"audits": len(audits), "steps": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--distractors", type=int, default=1000)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.rounds < 1 or args.distractors < 0:
        parser.error("Use positive rounds and a nonnegative distractor count.")
    evidence = run(args.rounds, args.distractors)
    correction = benchmark_correction()
    correction_writes = benchmark_correction_writes()
    lifecycle = benchmark_provider_lifecycle()
    if args.report:
        args.report.write_text(json.dumps({"engine": relate.__version__, "python": platform.python_version(),
                                           "platform": platform.system(), "architecture": platform.machine(),
                                           "evidence": evidence, "correction": correction, "correction_writes": correction_writes,
                                           "provider_lifecycle": lifecycle}, indent=2) + "\n",
                               encoding="utf-8")
