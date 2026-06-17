"""
tests/test_tools.py

Tool-level tests. Run from the project root with:
    pytest tests/

The search_listings tests are pure (no network). The LLM-backed tests
(suggest_outfit on an empty wardrobe) are skipped automatically when no
GROQ_API_KEY is set, so the suite still passes in an offline/CI environment.
The create_fit_card empty-outfit test is pure -- the guard returns BEFORE any
LLM call -- so it always runs.
"""

import os
import sys

import pytest

# make the project root importable when pytest is run from the repo root
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from tools import search_listings, suggest_outfit, create_fit_card
from utils.data_loader import get_example_wardrobe, get_empty_wardrobe

HAS_KEY = bool(os.environ.get("GROQ_API_KEY"))


# -- search_listings (pure, no network) ----------------------------------------

def test_search_returns_results():
    results = search_listings("vintage graphic tee", size=None, max_price=50)
    assert isinstance(results, list)
    assert len(results) > 0


def test_search_empty_results():
    # nothing under $5, nothing in XXS -> empty list, NOT an exception
    results = search_listings("designer ballgown", size="XXS", max_price=5)
    assert results == []


def test_search_price_filter():
    results = search_listings("jacket", size=None, max_price=10)
    assert all(item["price"] <= 10 for item in results)


def test_search_size_filter_case_insensitive():
    # "m" should match listings sized "M", "S/M", "M/L", etc.
    results = search_listings("jacket", size="m", max_price=None)
    assert all(
        "m" in item["size"].lower() or "one size" in item["size"].lower()
        for item in results
    )


def test_search_results_sorted_by_relevance():
    results = search_listings("vintage graphic tee", size=None, max_price=None)
    # top result should carry at least one of the obvious style signals
    assert results, "expected matches"
    top_tags = " ".join(results[0]["style_tags"]).lower() + " " + results[0]["title"].lower()
    assert any(k in top_tags for k in ("graphic", "tee", "vintage"))


# -- create_fit_card empty-outfit guard (pure, no network) ---------------------

def test_fit_card_empty_outfit_returns_message_not_exception():
    item = search_listings("vintage graphic tee", size=None, max_price=50)[0]
    result = create_fit_card("", item)
    assert isinstance(result, str)
    assert result.strip() != ""
    assert "outfit" in result.lower()  # informative, not just blank


def test_fit_card_whitespace_outfit_guarded():
    item = search_listings("vintage graphic tee", size=None, max_price=50)[0]
    result = create_fit_card("   \n  ", item)
    assert isinstance(result, str) and result.strip() != ""


# -- suggest_outfit empty-wardrobe (LLM-backed; skipped offline) ----------------

@pytest.mark.skipif(not HAS_KEY, reason="needs GROQ_API_KEY / network")
def test_suggest_outfit_empty_wardrobe_returns_nonempty():
    item = search_listings("vintage graphic tee", size=None, max_price=50)[0]
    result = suggest_outfit(item, get_empty_wardrobe())
    assert isinstance(result, str)
    assert result.strip() != ""


@pytest.mark.skipif(not HAS_KEY, reason="needs GROQ_API_KEY / network")
def test_suggest_outfit_with_wardrobe_returns_nonempty():
    item = search_listings("vintage graphic tee", size=None, max_price=50)[0]
    result = suggest_outfit(item, get_example_wardrobe())
    assert isinstance(result, str)
    assert result.strip() != ""