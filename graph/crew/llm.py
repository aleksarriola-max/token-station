"""One small LLM client for the whole crew. Provider-agnostic, no SDK dependency, free tier first.

Pick with LLM_PROVIDER=groq|anthropic (default: whichever key is set, Groq first).
  groq       GROQ_API_KEY (or GROQ_API_KEYS=k1,k2,... rotated on 429, same idea as the key split in a production app)
             model openai/gpt-oss-120b, built-in server-side `browser_search` tool, free tier available
  anthropic  ANTHROPIC_API_KEY, model claude-sonnet-5-5, server-side `web_search` tool
No key -> available() is False and the loop runs only its non-LLM parts (audit, verify, review, memory, report).
Keys are read from the environment only. Never commit one.
"""
from __future__ import annotations
import json, os, time

import requests

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"


class LLMError(RuntimeError):
    pass


def provider() -> str | None:
    want = os.environ.get("LLM_PROVIDER", "").lower()
    if want in ("groq", "anthropic"):
        return want
    if os.environ.get("GROQ_API_KEY") or os.environ.get("GROQ_API_KEYS"):
        return "groq"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    return None


def available() -> bool:
    return provider() is not None


def model_name() -> str:
    return os.environ.get("LLM_MODEL") or ("openai/gpt-oss-120b" if provider() == "groq" else "claude-sonnet-5-5")


def _groq_keys() -> list[str]:
    ks = [k.strip() for k in os.environ.get("GROQ_API_KEYS", "").split(",") if k.strip()]
    if os.environ.get("GROQ_API_KEY"):
        ks.append(os.environ["GROQ_API_KEY"].strip())
    return ks


def complete(system: str, user: str, search: bool = False, max_tokens: int = 2500) -> str:
    p = provider()
    if p == "groq":
        return _groq(system, user, search, max_tokens)
    if p == "anthropic":
        return _anthropic(system, user, search, max_tokens)
    raise LLMError("no LLM key set (GROQ_API_KEY or ANTHROPIC_API_KEY)")


def _groq(system, user, search, max_tokens):
    keys = _groq_keys()
    if not keys:
        raise LLMError("LLM_PROVIDER=groq but GROQ_API_KEY is not set")
    body = {"model": model_name(), "temperature": 0.2, "max_completion_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if search:
        body["tools"] = [{"type": "browser_search"}]
        body["tool_choice"] = "required"
    last = ""
    for i, k in enumerate(keys * 2):  # each key twice, so a rate-limited key gets one retry after the others were tried
        r = requests.post(GROQ_URL, headers={"Authorization": f"Bearer {k}"}, json=body, timeout=120)
        if r.status_code == 429:
            last = "rate limited"
            time.sleep(min(2 * (i + 1), 8))
            continue
        if r.status_code >= 400:
            raise LLMError(f"groq {r.status_code}: {r.text[:300]}")
        return r.json()["choices"][0]["message"].get("content") or ""
    raise LLMError(f"groq: {last}")


def _anthropic(system, user, search, max_tokens):
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise LLMError("LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set")
    body = {"model": model_name(), "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": user}]}
    if search:
        body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}]
    r = requests.post(ANTHROPIC_URL, headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}, json=body, timeout=180)
    if r.status_code >= 400:
        raise LLMError(f"anthropic {r.status_code}: {r.text[:300]}")
    return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")


def extract_json(text: str):
    """First balanced {...} in the reply, or None. Models wrap JSON in prose or fences."""
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = esc = False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                esc = (not esc and ch == "\\")
                if ch == '"' and not esc:
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    return None
