"""Discover BENJI filings from EDGAR and verify the exact series in each filing."""
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from time import sleep
from urllib.request import Request, urlopen

INDEX = "https://data.sec.gov/submissions/CIK0001786958.json"
SERIES = "S000067043"
FUND_NAME = "Franklin OnChain U.S. Government Money Fund"


def filings(index):
    recent = index["filings"]["recent"]
    for form, accession in zip(recent["form"], recent["accessionNumber"], strict=True):
        if form in ("N-MFP3", "N-MFP3/A") and re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
            yield accession


def verify_document(content):
    root = ET.fromstring(content)
    values = {}
    for node in root.iter():
        tag = node.tag.rsplit("}", 1)[-1].lower()
        if tag in {"seriesid", "nameofseries", "reportdate"} and node.text:
            values.setdefault(tag, set()).add(node.text.strip())
    if not {"seriesid", "nameofseries", "reportdate"} <= values.keys():
        raise ValueError("EDGAR filing is missing the series or report date.")
    if values.get("seriesid") != {SERIES} or values.get("nameofseries") != {FUND_NAME}:
        return None
    cutoff, = values["reportdate"]
    return {"fund": "benji", "series": SERIES, "as_of": date.fromisoformat(cutoff).isoformat(),
            "sha256": hashlib.sha256(content).hexdigest(), "status": "document_identified"}


def discover(state, now, fetch):
    """Keep the last successful evidence if the index or any filing is unavailable."""
    try:
        accessions = list(dict.fromkeys(filings(json.loads(fetch(INDEX)))))[:12]
        known = state.setdefault("examined", {})
        hits = state.setdefault("documents", {})
        for accession in accessions:
            if accession in known:
                continue
            base = "https://www.sec.gov/Archives/edgar/data/1786958/" + accession.replace("-", "")
            record = verify_document(fetch(base + "/primary_doc.xml"))
            known[accession] = bool(record)
            if record:
                hits[accession] = {**record, "accession": accession, "url": base + "/" + accession + "-index.htm"}
        state["last_success"] = now
        state["status"] = "checked"
    except (OSError, ValueError, KeyError, ET.ParseError) as error:
        state["status"] = "unavailable"
        state["error_type"] = type(error).__name__
    state["last_attempt"] = now


def fetch_sec(url, contact):
    sleep(0.3)
    with urlopen(Request(url, headers={"User-Agent": f"Token Station Research ({contact})"}), timeout=12) as response:
        content = response.read(3_000_001)
    if len(content) > 3_000_000:
        raise ValueError("EDGAR response exceeds the supported size.")
    return content
