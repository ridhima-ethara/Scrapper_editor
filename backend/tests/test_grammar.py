"""End-to-end tests for the grammar service (LanguageTool HTTP API).

These tests hit the real LanguageTool public endpoint, so they require network
access.  Run with::

    cd /app/backend && python -m pytest tests/test_grammar.py -v -s
"""
import asyncio
import pytest

from grammar import check_text, summarize, close_client


@pytest.fixture(autouse=True)
async def _close_after():
    yield
    await close_client()


@pytest.mark.asyncio
async def test_clean_prompt_passes():
    result = await check_text(
        "A red car drives slowly down the street under bright sunlight."
    )
    assert result.get("error") is None, f"service error: {result.get('error')}"
    # Clean text might still get 0-1 stylistic hits; the bucket totals tell the story.
    summary = summarize(result["issues"])
    assert summary["SPELLING"] == 0


@pytest.mark.asyncio
async def test_spelling_errors_are_flagged():
    text = "This sentance has mispeled wrods that should be caught."
    result = await check_text(text)
    assert result.get("error") is None
    summary = summarize(result["issues"])
    assert summary["SPELLING"] >= 2, f"expected spelling hits, got: {summary} / {result['issues']}"


@pytest.mark.asyncio
async def test_punctuation_errors_are_flagged():
    text = "this sentence has no capital and double commas,, and  consecutive spaces"
    result = await check_text(text)
    assert result.get("error") is None
    summary = summarize(result["issues"])
    assert summary["PUNCTUATION"] >= 1, f"expected punctuation hits, got: {summary}"


@pytest.mark.asyncio
async def test_grammar_errors_are_flagged():
    text = "He go to the store yesterday and buyed three apple."
    result = await check_text(text)
    assert result.get("error") is None
    # Mix of grammar + spelling hits — total > 0 is enough.
    assert result["total"] >= 1, f"expected at least one issue, got: {result}"


@pytest.mark.asyncio
async def test_empty_text_short_circuits():
    result = await check_text("")
    assert result == {"passed": True, "total": 0, "issues": []}


@pytest.mark.asyncio
async def test_replacements_are_surfaced():
    """LanguageTool should return suggested replacements for known typos."""
    result = await check_text("The sentance is wrong.")
    assert result.get("error") is None
    typo_hits = [i for i in result["issues"] if i["type"] == "SPELLING"]
    assert typo_hits, "expected at least one spelling issue"
    assert typo_hits[0]["replacements"], "expected replacement suggestions"
    assert "sentence" in [r.lower() for r in typo_hits[0]["replacements"]]


if __name__ == "__main__":
    # Quick smoke run without pytest
    async def main():
        for label, text in [
            ("clean", "A red car drives slowly down the street."),
            ("typos", "This sentance has mispeled wrods."),
            ("punct", "this is bad,, and  has spaces"),
            ("grammar", "He go to store yesterday and buyed apple."),
        ]:
            r = await check_text(text)
            print(f"\n=== {label} ===")
            print(f"  total={r['total']} summary={summarize(r['issues'])} error={r.get('error')}")
            for i in r["issues"][:5]:
                print(f"    [{i['type']:11s}] {i['rule']:30s} {i['message'][:70]}")
        await close_client()
    asyncio.run(main())
