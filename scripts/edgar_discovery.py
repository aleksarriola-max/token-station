"""Discover BENJI filings from EDGAR and verify the exact series in each filing."""
import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen

INDEX = "https://data.sec.gov/submissions/CIK0001786958.json"
SERIES = "S000067043"
EXTRACTION_VERSION = 4
FUND_NAME = "Franklin OnChain U.S. Government Money Fund"


def filings(index):
    recent = index["filings"]["recent"]
    for form, accession in zip(recent["form"], recent["accessionNumber"], strict=True):
        if form in ("N-MFP3", "N-MFP3/A") and re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
            yield accession, form


def verify_document(content):
    root = ET.fromstring(content)
    general = root.findall("./{*}formData/{*}generalInfo")
    if len(general) != 1:
        raise ValueError("Expected one EDGAR generalInfo block.")
    values = {}
    for field in ("seriesId", "nameOfSeries", "reportDate", "cik"):
        nodes = general[0].findall(f"./{{*}}{field}")
        if len(nodes) != 1 or not (nodes[0].text or "").strip():
            raise ValueError("EDGAR generalInfo lacks a unique series, filer or report date.")
        values[field] = nodes[0].text.strip()
    if (values["seriesId"], values["nameOfSeries"], values["cik"].lstrip("0")) != (SERIES, FUND_NAME, "1786958"):
        return None
    forms = root.findall("./{*}headerData/{*}submissionType")
    form = (forms[0].text or "").strip() if len(forms) == 1 else ""
    if form not in ("N-MFP3", "N-MFP3/A"):
        raise ValueError("Expected one supported EDGAR submission type.")
    cutoff = values["reportDate"]
    record = {"fund": "benji", "series": SERIES, "as_of": date.fromisoformat(cutoff).isoformat(),
              "sha256": hashlib.sha256(content).hexdigest(), "status": "document_identified",
              "extraction_version": EXTRACTION_VERSION, "form": form}
    accountants = root.findall("./{*}formData/{*}seriesLevelInfo/{*}indpPubAccountant/{*}name")
    if len(accountants) == 1 and (accountants[0].text or "").strip():
        record["reported_accountant"] = {"name": accountants[0].text.strip(),
                                         "locator": "formData/seriesLevelInfo/indpPubAccountant/name"}
    schedule = root.findall("./{*}formData/{*}scheduleOfPortfolioSecuritiesInfo")
    if schedule:
        categories = {}
        incomplete = 0
        for row in schedule:
            category = row.findtext("./{*}investmentCategory", "").strip()
            raw_value = row.findtext("./{*}includingValueOfAnySponsorSupport", "").strip()
            try:
                value = Decimal(raw_value)
            except InvalidOperation:
                incomplete += 1
                continue
            if not category or not value.is_finite() or value < 0 or value > Decimal("1000000000000000"):
                incomplete += 1
                continue
            count, total = categories.get(category, (0, Decimal(0)))
            categories[category] = (count + 1, total + value)
        record["portfolio_schedule"] = {
            "rows": len(schedule), "incomplete_rows": incomplete,
            "value_field": "includingValueOfAnySponsorSupport",
            "categories": [{"name": name, "rows": count, "reported_value_usd": format(total, "f")}
                           for name, (count, total) in sorted(categories.items())],
        }
    return record


def discover(state, now, fetch):
    """Keep the last successful evidence if the index or any filing is unavailable."""
    state["last_attempt"] = now
    state.pop("error_type", None)
    state["failures"] = []
    state["checked_in_window"] = 0
    try:
        accessions = dict(list(filings(json.loads(fetch(INDEX))))[:12])
    except (OSError, ValueError, KeyError, TypeError) as error:
        state["status"] = "unavailable"
        state["error_type"] = type(error).__name__
        return

    known = state.setdefault("examined", {})
    hits = state.setdefault("documents", {})
    for accession, form in accessions.items():
        cached = hits.get(accession, {})
        if accession in known and (not known[accession] or (
                cached.get("extraction_version") == EXTRACTION_VERSION and cached.get("form") == form)):
            state["checked_in_window"] += 1
            continue
        base = "https://www.sec.gov/Archives/edgar/data/1786958/" + accession.replace("-", "")
        try:
            record = verify_document(fetch(base + "/primary_doc.xml"))
            if record and record["form"] != form:
                raise ValueError("EDGAR index disagrees with the filing submission type.")
        except (OSError, ValueError, KeyError, ET.ParseError) as error:
            state["failures"].append({"accession": accession, "kind": type(error).__name__})
            if isinstance(error, HTTPError) and error.code in (403, 429):
                break
            continue
        known[accession] = bool(record)
        state["checked_in_window"] += 1
        if record:
            hits[accession] = {**record, "accession": accession, "url": base + "/" + accession + "-index.htm"}
    state["window_size"] = len(accessions)
    state["status"] = "partial" if state["failures"] else "checked"
    if not state["failures"]:
        state["last_success"] = now


def fetch_sec(url, contact):
    sleep(0.3)
    with urlopen(Request(url, headers={"User-Agent": f"Token Station Research ({contact})"}), timeout=8) as response:
        content = response.read(3_000_001)
    if len(content) > 3_000_000:
        raise ValueError("EDGAR response exceeds the supported size.")
    return content


def inspect_local_filing(path, accession):
    if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
        raise ValueError("Provide an EDGAR accession in its standard hyphenated form.")
    with path.open("rb") as handle:
        content = handle.read(3_000_001)
    if len(content) > 3_000_000:
        raise ValueError("Filing exceeds the supported size.")
    document = verify_document(content)
    if document is None:
        raise ValueError("The XML does not identify the BENJI series and registrant.")
    return {**document, "accession": accession, "capture": "operator_supplied",
            "status": "identity_checked", "accession_verified_online": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Inspect identity in a local BENJI N-MFP3 XML copy.")
    parser.add_argument("xml", type=Path)
    parser.add_argument("accession")
    args = parser.parse_args()
    try:
        print(json.dumps(inspect_local_filing(args.xml, args.accession), indent=2))
    except (OSError, ValueError, ET.ParseError) as error:
        parser.exit(1, f"Unable to verify filing identity: {error}\n")
