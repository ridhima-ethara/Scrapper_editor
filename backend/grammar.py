"""
Async grammar / spelling / punctuation checker.

Backed by the official LanguageTool public HTTP API
(https://api.languagetool.org/v2/check) so the service works without a local
Java runtime.  If the user later wires up a self-hosted LanguageTool, set
``LANGUAGETOOL_URL`` in the environment and we'll point at that instead.

Design notes:
- A single shared ``httpx.AsyncClient`` provides connection pooling and lets us
  set a sane default timeout / retry budget.
- We surface errors instead of silently swallowing them, so the caller can show
  the tasker / admin a real status.
- LanguageTool's ~30 rule categories are mapped down to three buckets the rest
  of the codebase already speaks: ``SPELLING``, ``GRAMMAR``, ``PUNCTUATION``.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────
LT_URL = os.environ.get("LANGUAGETOOL_URL", "https://api.languagetool.org/v2/check")
LT_LANGUAGE = os.environ.get("LANGUAGETOOL_LANGUAGE", "en-US")
LT_TIMEOUT_S = float(os.environ.get("LANGUAGETOOL_TIMEOUT", "8.0"))

# ── Category mapping ──────────────────────────────────────────────────────
# LanguageTool returns rule.category.id values like "TYPOS", "GRAMMAR", etc.
# Map them to the three buckets the rest of our codebase already uses.
_CATEGORY_BUCKET: dict[str, str] = {
    "TYPOS": "SPELLING",
    "POSSIBLE_TYPO": "SPELLING",
    "MISC": "SPELLING",
    "GRAMMAR": "GRAMMAR",
    "SEMANTICS": "GRAMMAR",
    "COMPOUNDING": "GRAMMAR",
    "CONFUSED_WORDS": "GRAMMAR",
    "COLLOCATIONS": "GRAMMAR",
    "STYLE": "GRAMMAR",
    "REDUNDANCY": "GRAMMAR",
    "WORD_CHOICE": "GRAMMAR",
    "PLAIN_ENGLISH": "GRAMMAR",
    "PUNCTUATION": "PUNCTUATION",
    "TYPOGRAPHY": "PUNCTUATION",
    "CASING": "PUNCTUATION",
}


def _bucket_for(category_id: str) -> str:
    return _CATEGORY_BUCKET.get(category_id, "GRAMMAR")


# ── Shared HTTP client (lazy) ─────────────────────────────────────────────
_client: Optional[httpx.AsyncClient] = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(LT_TIMEOUT_S),
            headers={"User-Agent": "EtharaAI-Grammar/1.0"},
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )
    return _client


async def close_client() -> None:
    """Call from application shutdown to release the pooled connections."""
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
        _client = None


# ── Public API ────────────────────────────────────────────────────────────
async def check_text(
    text: str,
    *,
    language: str | None = None,
    max_issues: int = 30,
) -> dict:
    """Run LanguageTool against ``text``.

    Returns a dict with shape::

        {
          "passed": bool,
          "total": int,
          "issues": [
            {
              "type": "SPELLING" | "GRAMMAR" | "PUNCTUATION",
              "rule": str,
              "message": str,
              "context": str,
              "offset": int,
              "length": int,
              "replacements": [str, ...]
            },
            ...
          ],
          "error": Optional[str]     # only present if the API call failed
        }
    """
    text = (text or "").strip()
    if not text:
        return {"passed": True, "total": 0, "issues": []}

    client = _get_client()
    payload = {
        "text": text,
        "language": language or LT_LANGUAGE,
        # disable rules that punish creative prose (e.g. WHITESPACE_RULE noise)
        "disabledRules": "WHITESPACE_RULE",
        "enabledOnly": "false",
    }

    try:
        resp = await client.post(LT_URL, data=payload)
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPStatusError as e:
        logger.warning("LanguageTool returned %s: %s", e.response.status_code, e.response.text[:200])
        return {"passed": False, "total": 0, "issues": [], "error": f"LanguageTool HTTP {e.response.status_code}"}
    except httpx.HTTPError as e:
        logger.warning("LanguageTool transport error: %s", e)
        return {"passed": False, "total": 0, "issues": [], "error": f"LanguageTool unreachable: {e}"}
    except ValueError as e:
        logger.warning("LanguageTool returned malformed JSON: %s", e)
        return {"passed": False, "total": 0, "issues": [], "error": "LanguageTool returned malformed JSON"}

    raw_matches = data.get("matches", []) or []
    issues = []
    for m in raw_matches[:max_issues]:
        rule = m.get("rule", {}) or {}
        category = (rule.get("category", {}) or {}).get("id", "GRAMMAR")
        issues.append({
            "type": _bucket_for(category),
            "rule": rule.get("id", ""),
            "message": m.get("message", ""),
            "context": (m.get("context", {}) or {}).get("text", ""),
            "offset": m.get("offset", 0),
            "length": m.get("length", 0),
            "replacements": [r.get("value", "") for r in (m.get("replacements") or [])[:3]],
        })

    return {
        "passed": len(raw_matches) == 0,
        "total": len(raw_matches),
        "issues": issues,
    }


def summarize(issues: list[dict]) -> dict[str, int]:
    """Count issues by bucket — handy for logging / dashboard widgets."""
    out: dict[str, int] = {"SPELLING": 0, "GRAMMAR": 0, "PUNCTUATION": 0}
    for it in issues or []:
        bucket = it.get("type", "GRAMMAR")
        out[bucket] = out.get(bucket, 0) + 1
    return out
