"""Discover primary-source leads and verify a supported issuer document."""
from hashlib import sha256
from io import BytesIO
import re
import subprocess
from urllib.parse import urldefrag

from graph.agent import MODEL

ANNUAL_REPORT = "https://www.franklintempleton.com/forms-literature/download-preview/29386-AFSOI"
MAX_BYTES = 4 * 1024 * 1024
REPORT_HEADING = "Report of Independent Registered Public Accounting Firm"
FUND_NAME = "Franklin OnChain U.S. Government Money Fund"


def discover_benji_report() -> str:
    """Use only URLs returned by the search tool, with no model-generated fetches."""
    import anthropic

    response = anthropic.Anthropic(timeout=45).messages.create(
        model=MODEL, max_tokens=600,
        tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3,
                "allowed_domains": ["franklintempleton.com", "sec.gov"]}],
        messages=[{"role": "user", "content": (
            "Find the issuer-hosted complete annual report PDF for Franklin OnChain U.S. "
            "Government Money Fund (BENJI/FOBXX) for the fiscal year ended March 31, 2026. "
            "Find the report containing the signed independent auditor opinion."
        )}],
    )
    for block in response.content:
        if block.type != "web_search_tool_result" or not isinstance(block.content, list):
            continue
        for result in block.content:
            if result.type == "web_search_result" and urldefrag(result.url).url == ANNUAL_REPORT:
                return ANNUAL_REPORT
    raise ValueError("search returned no issuer report supported by the live verifier")


def fetch_report(url: str) -> bytes:
    if url != ANNUAL_REPORT:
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


def verify_live_report(url: str) -> tuple[dict, str]:
    from pypdf import PdfReader

    content = fetch_report(url)
    reader = PdfReader(BytesIO(content))
    evidence = parse_report(page.extract_text() for page in reader.pages)
    return evidence, sha256(content).hexdigest()
