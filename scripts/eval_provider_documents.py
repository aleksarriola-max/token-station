"""Exercise provider verifiers on real public documents, including wrong-document controls."""
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from graph.crew.live_evidence import ANNUAL_REPORT, ONDO_ADV, MAX_BYTES, parse_report, parse_ondo_adv
from pypdf import PdfReader

SHAREHOLDER_REPORT = "https://www.franklintempleton.com/forms-literature/download-preview/9001-ATSR"
FACTSHEET = "https://www.franklintempleton.com/forms-literature/download/29386-FF"


def fetch_pages(url):
    result = subprocess.run(
        ["curl", "--disable", "--fail", "--silent", "--show-error", "--max-time", "20",
         "--max-filesize", str(MAX_BYTES), "--proto", "=https", url],
        check=True, capture_output=True, timeout=25,
    )
    if not result.stdout.startswith(b"%PDF-") or len(result.stdout) > MAX_BYTES:
        raise ValueError("Expected a bounded primary-source PDF.")
    return [page.extract_text() for page in PdfReader(BytesIO(result.stdout)).pages]


def evaluate():
    cases = [
        ("BENJI financial statements", ANNUAL_REPORT, parse_report, "PricewaterhouseCoopers LLP"),
        ("Ondo Form ADV", ONDO_ADV, parse_ondo_adv, "BPM LLP"),
        ("BENJI shareholder report", SHAREHOLDER_REPORT, parse_report, None),
        ("BENJI fact sheet", FACTSHEET, parse_report, None),
        ("BENJI financial statements for the Ondo task", ANNUAL_REPORT, parse_ondo_adv, None),
        ("Ondo Form ADV for the BENJI task", ONDO_ADV, parse_report, None),
    ]
    fetched = {}
    results = []
    for label, url, parser, expected in cases:
        if url not in fetched:
            try:
                fetched[url] = fetch_pages(url)
            except (OSError, ValueError, subprocess.SubprocessError):
                fetched[url] = None
        pages = fetched[url]
        if pages is None:
            results.append({"case": label, "result": "source_unavailable", "expected": expected})
            continue
        started = perf_counter()
        try:
            actual = parser(pages)["value"]
        except ValueError:
            actual = None
        results.append({"case": label, "result": "pass" if actual == expected else "fail",
                        "expected": expected, "actual": actual,
                        "parse_ms": round((perf_counter() - started) * 1000, 2)})
    counts = {key: sum(row["result"] == key for row in results)
              for key in ("pass", "fail", "source_unavailable")}
    print(json.dumps({"results": results, "counts": counts}, indent=2))
    return int(counts["fail"] > 0 or counts["source_unavailable"] > 0)


if __name__ == "__main__":
    raise SystemExit(evaluate())
