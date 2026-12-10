"""Verifier: plain code, no LLM. A proposal is only worth a human's time if the page really says it.

The agent supplies (value, url, quote). The Verifier fetches the URL itself and checks, mechanically:
  1. the quote appears on that page (whitespace/case/punctuation-insensitive, otherwise verbatim)
  2. the proposed organisation's name appears inside the quote
  3. the quote names the right kind of role (custodian, auditor, ...)
  4. the fund (ticker or name) appears in or right next to the quote
Page text is never given to an LLM here, so a page cannot talk the Verifier into anything.
"""
from __future__ import annotations
import re
from html.parser import HTMLParser

import requests

ROLE_WORDS = {"custodian": r"custod", "administrator": r"administrat", "auditor": r"audit", "transfer_agent": r"transfer agent"}
STOP = {"the", "llc", "llp", "inc", "corp", "corporation", "ltd", "co", "company", "of", "and"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def fetch_text(url: str) -> str:
    if not re.match(r"^https?://", url):
        raise ValueError("only http(s) URLs")
    r = requests.get(url, timeout=25, headers={"User-Agent": "token-station-analyst-loop/1.0 (hackathon research tool)"}, stream=True)
    r.raise_for_status()
    raw = r.raw.read(2_500_000, decode_content=True).decode(r.encoding or "utf-8", errors="replace")
    if "html" in r.headers.get("content-type", "") or "<html" in raw[:500].lower():
        p = _Text()
        p.feed(raw)
        return " ".join(p.parts)
    return raw


def norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-").replace("\xa0", " ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9$%.,'\" -]", " ", s)).strip()


def core_words(name: str) -> list[str]:
    return [w for w in re.sub(r"[^a-z0-9 ]", " ", name.lower()).split() if w not in STOP]


def verify(gap: dict, prop: dict, fetcher=fetch_text) -> dict:
    checks = {"quote_on_page": False, "value_in_quote": False, "role_in_quote": False, "fund_near_quote": False}
    quote, value = (prop.get("quote") or "").strip(), (prop.get("value") or "").strip()
    if len(quote) < 20 or not value or not prop.get("url"):
        return {"ok": False, "reason": "incomplete proposal (needs value, url and a quote of at least 20 characters)", "checks": checks}
    try:
        page = fetcher(prop["url"])
    except Exception as e:  # network, 404, bad scheme
        return {"ok": False, "reason": f"could not fetch the page ({type(e).__name__})", "checks": checks}
    pn, qn = norm(page), norm(quote)
    pos = pn.find(qn)
    checks["quote_on_page"] = pos >= 0
    if pos < 0:
        return {"ok": False, "reason": "the quote does not appear on that page", "checks": checks}
    words = core_words(value)
    checks["value_in_quote"] = bool(words) and all(w in qn for w in words)
    checks["role_in_quote"] = bool(re.search(ROLE_WORDS[gap["field"]], qn))
    window = pn[max(0, pos - 1000): pos + len(qn) + 1000]
    aliases = {a.lower() for a in (gap.get("ticker"), gap.get("fund"), gap.get("fund_name")) if a}
    checks["fund_near_quote"] = any(norm(a) in window for a in aliases)
    failed = [k for k, v in checks.items() if not v]
    labels = {"value_in_quote": "the quote does not contain the organisation's name", "role_in_quote": f"the quote does not mention the {gap['field'].replace('_', ' ')} role",
              "fund_near_quote": "the fund is not named in or next to the quote"}
    return {"ok": not failed, "reason": "; ".join(labels[k] for k in failed), "checks": checks}
