"""Discover primary-source leads and verify a supported issuer document."""
from hashlib import sha256
from io import BytesIO
import re
import subprocess
from urllib.parse import urldefrag

from graph.agent import MODEL

ANNUAL_REPORT = "https://www.franklintempleton.com/forms-literature/download-preview/29386-AFSOI"
ONDO_ADV = "https://reports.adviserinfo.sec.gov/reports/ADV/325197/PDF/325197.pdf"
REPORTS = {"benji": ANNUAL_REPORT, "ousg": ONDO_ADV}
SEARCH_PROMPTS = {
    "benji": "Find the issuer annual report PDF for BENJI's fiscal year ended March 31, 2026, with the signed audit opinion.",
    "ousg": "Find the Form ADV PDF for Ondo Capital Management (CRD 325197) with Schedule D for the Ondo I LP auditor.",
}
MAX_BYTES = 4 * 1024 * 1024
REPORT_HEADING = "Report of Independent Registered Public Accounting Firm"
FUND_NAME = "Franklin OnChain U.S. Government Money Fund"


def discover_report(fund: str) -> str:
    """Use only URLs returned by the search tool, with no model-generated fetches."""
    import anthropic

    response = anthropic.Anthropic(timeout=45).messages.create(
        model=MODEL, max_tokens=600,
        tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3,
                "allowed_domains": ["franklintempleton.com", "sec.gov"]}],
        messages=[{"role": "user", "content": SEARCH_PROMPTS[fund]}],
    )
    for block in response.content:
        if block.type != "web_search_tool_result" or not isinstance(block.content, list):
            continue
        for result in block.content:
            if result.type == "web_search_result" and urldefrag(result.url).url == REPORTS[fund]:
                return REPORTS[fund]
    raise ValueError("search returned no issuer report supported by the live verifier")


def fetch_report(url: str) -> bytes:
    if url not in REPORTS.values():
        raise ValueError("source URL is outside the supported issuer-document adapter")
    try:
        content = subprocess.run(
            ["curl", "--disable", "--fail", "--silent", "--show-error", "--max-time", "15",
             "--max-filesize", str(MAX_BYTES), "--proto", "=https", url],
            check=True, capture_output=True, timeout=20,
        ).stdout
    except (subprocess.SubprocessError, OSError) as error:
        raise ValueError("issuer report could not be fetched with curl") from error
    if len(content) > MAX_BYTES or not content.startswith(b"%PDF-"):
        raise ValueError("issuer response is not a supported PDF")
    return content


def parse_report(pages) -> dict:
    """Tie the fund, reporting period, audit opinion, and signer to one page."""
    matches = []
    for number, page in enumerate(pages, 1):
        page = " ".join(page.split())
        if not all(part.lower() in page.lower() for part in (
            REPORT_HEADING, FUND_NAME, "We have audited", "March 31, 2026"
        )):
            continue
        signer = re.search(r"/s/\s*([A-Za-z][A-Za-z &.,-]+? LLP)\b", page)
        if signer and "May 21, 2026" in page[signer.end():signer.end() + 180]:
            matches.append((number, signer.group(1)))
    if len(matches) != 1:
        raise ValueError("could not verify a unique signed BENJI audit opinion for the target period")
    page, signer = matches[0]
    return {
        "fund": "benji", "role": "auditor", "value": signer,
        "as_of": "2026-03-31", "published": "2026-05-21", "url": ANNUAL_REPORT,
        "location": f"PDF page {page}, {REPORT_HEADING}, opinion and signature",
        "scope": "Financial statements and financial highlights for the fiscal year ended March 31, 2026.",
    }


def parse_ondo_adv(pages: list[str]) -> dict:
    """Check the private fund's named auditor in the dated regulatory filing."""
    if not pages:
        raise ValueError("Form ADV contains no pages")
    cover = " ".join(pages[0].split())
    if "ONDO CAPITAL MANAGEMENT LLC" not in cover or "CRD Number: 325197" not in cover:
        raise ValueError("unexpected Form ADV adviser")
    stamp = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\s+\d{1,2}:\d{2}:\d{2} [AP]M", cover)
    if not stamp:
        raise ValueError("Form ADV filing date is missing")
    from datetime import date

    month, day, year = map(int, stamp.groups())
    as_of = date(year, month, day).isoformat()
    names = set()
    for page in pages:
        page = " ".join(page.split())
        sections = re.split(r"Name of the private fund:\s*", page, flags=re.I)[1:]
        for section in sections:
            if not re.match(r"ONDO I LP\s+\(b\)", section, re.I):
                continue
            match = re.search(
                r"\bAuditors\b.*?Name of the auditing firm:\s*(.+?)\s+\(c\)", section,
            )
            if match:
                names.add(match.group(1))
    if len(names) != 1:
        raise ValueError("Form ADV does not identify one auditor in the Ondo I LP section")
    return {
        "fund": "ousg", "role": "auditor", "value": names.pop(), "as_of": as_of,
        "published": as_of, "url": ONDO_ADV,
        "location": "Schedule D, section 7.B.(1), Ondo I LP, question 23(b)",
        "scope": f"Auditing firm listed in Ondo Capital Management's Form ADV dated {as_of} for Ondo I LP.",
    }


def verify_live_report(url: str) -> tuple[dict, str]:
    from pypdf import PdfReader

    content = fetch_report(url)
    reader = PdfReader(BytesIO(content))
    pages = [page.extract_text() for page in reader.pages]
    evidence = parse_report(pages) if url == ANNUAL_REPORT else parse_ondo_adv(pages)
    return evidence, sha256(content).hexdigest()
