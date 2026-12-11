"""Compare keyword-only acceptance with Relate evidence checks on labeled cases."""
import argparse
from statistics import median, quantiles
from time import perf_counter

import relate
from review import EVIDENCE, investigate_exposure


def run(rounds, scale):
    issuer, fees = EVIDENCE
    position = dict(issuer, id="synthetic-ustb", fund="ustb", summary="USTB discloses the BUIDL position weight.")
    cases = [
        ("published corpus", EVIDENCE, "unverified"),
        ("synthetic dated position", [position], "supported"),
        ("synthetic undated position", [dict(position, date=None)], "unverified"),
        ("synthetic conflicting weights", [position, dict(position, id="conflict", weight=900)], "conflict"),
        ("synthetic distinct cutoffs", [position, dict(position, id="older", date="2026-10-05", weight=900)], "supported"),
        ("synthetic partial disclosure", [dict(position, weight=None)], "unverified"),
    ]
    distractors = [dict(issuer, id=f"other-fund-{index}") for index in range(scale)]
    with relate.connect(":memory:") as conn:
        conn.execute("CREATE (:Fund {id:'ustb'}), (:Fund {id:'ousg'}), (:Fund {id:'buidl'})")
        timings = []
        keyword_correct = relate_correct = 0
        for label, corpus, expected in cases:
            docs = list(corpus) + distractors
            keyword = "supported" if any("buidl" in doc["summary"].lower() for doc in docs) else "unverified"
            for _ in range(rounds):
                started = perf_counter()
                result = investigate_exposure(conn, "ustb", docs)
                timings.append(1000 * (perf_counter() - started))
            actual = result["status"]
            keyword_correct += keyword == expected
            relate_correct += actual == expected
            print(f"{label}: expected={expected}, keyword={keyword}, relate={actual}")
        print(f"Keyword {keyword_correct}/{len(cases)}; Relate {relate_correct}/{len(cases)}")
        print(f"Relate native query and evidence assembly: median {median(timings):.2f} ms, "
              f"p95 {quantiles(timings, n=20, method='inclusive')[18]:.2f} ms, {len(timings)} samples.")
        if relate_correct != len(cases):
            raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--distractors", type=int, default=1000)
    args = parser.parse_args()
    if args.rounds < 1 or args.distractors < 0:
        parser.error("Use positive rounds and a nonnegative distractor count.")
    run(args.rounds, args.distractors)
