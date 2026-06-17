"""
tools.py

The three required FitFindr tools. Each tool is a standalone function that
can be called and tested independently before being wired into the agent loop.

Complete and test each tool before moving to agent.py.

Tools:
    search_listings(description, size, max_price)  → list[dict]
    suggest_outfit(new_item, wardrobe)              → str
    create_fit_card(outfit, new_item)               → str
"""

import os
import re

from dotenv import load_dotenv
from groq import Groq

from utils.data_loader import load_listings

load_dotenv()

MODEL = "llama-3.3-70b-versatile"

# ── Groq client ───────────────────────────────────────────────────────────────

def _tokenize(text: str) -> list[str]:
    """Split text into lowercase word tokens for lightweight keyword matching."""
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _size_matches(requested_size: str | None, listing_size: str | None) -> bool:
    """Return True when the requested size is compatible with a listing size."""
    if not requested_size:
        return True
    if not listing_size:
        return False

    requested = requested_size.strip().lower()
    listing = listing_size.strip().lower()
    if requested == listing:
        return True

    # Allow common multi-size / flexible listings like "S/M" or "one size".
    requested_tokens = {tok for tok in re.split(r"[^a-z0-9]+", requested) if tok}
    listing_tokens = {tok for tok in re.split(r"[^a-z0-9]+", listing) if tok}
    if requested_tokens and requested_tokens & listing_tokens:
        return True

    # Fallback to substring matching so "m" matches "s/m" and "size 8" matches "8-10".
    return requested in listing or listing in requested

def _get_groq_client():
    """Initialize and return a Groq client using GROQ_API_KEY from .env."""
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise ValueError(
            "GROQ_API_KEY not set. Add it to a .env file in the project root."
        )
    return Groq(api_key=api_key)


# ── Tool 1: search_listings ───────────────────────────────────────────────────

def search_listings(
    description: str,
    size: str | None = None,
    max_price: float | None = None,
) -> list[dict]:
    """
    Search the mock listings dataset for items matching the description,
    optional size, and optional price ceiling.

    Args:
        description: Keywords describing what the user is looking for
                     (e.g., "vintage graphic tee").
        size:        Size string to filter by, or None to skip size filtering.
                     Matching is case-insensitive (e.g., "M" matches "S/M").
        max_price:   Maximum price (inclusive), or None to skip price filtering.

    Returns:
        A list of matching listing dicts, sorted by relevance (best match first).
        Returns an empty list if nothing matches — does NOT raise an exception.

    Each listing dict has the following fields:
        id, title, description, category, style_tags (list), size,
        condition, price (float), colors (list), brand, platform

    TODO:
        1. Load all listings with load_listings().
        2. Filter by max_price and size (if provided).
        3. Score each remaining listing by keyword overlap with `description`.
        4. Drop any listings with a score of 0 (no relevant matches).
        5. Sort by score, highest first, and return the listing dicts.

    Before writing code, fill in the Tool 1 section of planning.md.
    """
    try:
        listings = load_listings()
    except Exception as exc:  # data file missing / corrupt -> stay graceful
        print(f"[search_listings] could not load listings: {exc}")
        return []

    stopwords = {
        "a", "an", "the", "i", "im", "for", "with", "under", "over", "in", "on",
        "of", "and", "or", "my", "me", "that", "this", "to", "at", "is", "are",
        "be", "looking", "want", "need", "size", "mostly", "wear", "what", "whats",
        "out", "there", "how", "would", "style", "it", "secondhand", "thrift",
        "thrifted", "find", "please", "like", "some", "something", "really",
    }

    query_tokens = [
        tok
        for tok in re.findall(r"[a-z0-9]+", description.lower())
        if tok not in stopwords and len(tok) > 1
    ]
    desc_lower = description.lower()
    scored: list[tuple[int, float, dict]] = []

    for item in listings:
        if max_price is not None and item["price"] > max_price:
            continue
        if not _size_matches(size, item["size"]):
            continue

        tags = [t.lower() for t in item.get("style_tags", [])]
        strong = (
            f"{item.get('title', '')} {' '.join(item.get('style_tags', []))} {item.get('category', '')}"
        ).lower()
        full = (
            strong
            + " "
            + item.get("description", "").lower()
            + " "
            + " ".join(item.get("colors", [])).lower()
            + " "
            + str(item.get("brand")).lower()
        )

        score = 0
        for tok in query_tokens:
            if tok in tags:
                score += 3
            elif tok in strong:
                score += 2
            elif tok in full:
                score += 1

        for tag in tags:
            if " " in tag and tag in desc_lower:
                score += 2

        if score > 0:
            scored.append((score, item["price"], item))

    scored.sort(key=lambda s: (-s[0], s[1]))
    return [item for _, _, item in scored]


# ── Tool 2: suggest_outfit ────────────────────────────────────────────────────

def suggest_outfit(new_item: dict, wardrobe: dict) -> str:
    """
    Given a thrifted item and the user's wardrobe, suggest 1–2 complete outfits.

    Args:
        new_item: A listing dict (the item the user is considering buying).
        wardrobe: A wardrobe dict with an 'items' key containing a list of
                  wardrobe item dicts. May be empty — handle this gracefully.

    Returns:
        A non-empty string with outfit suggestions.
        If the wardrobe is empty, offer general styling advice for the item
        rather than raising an exception or returning an empty string.

    TODO:
        1. Check whether wardrobe['items'] is empty.
        2. If empty: call the LLM with a prompt for general styling ideas
           (what kinds of items pair well, what vibe it suits, etc.).
        3. If not empty: format the wardrobe items into a prompt and ask
           the LLM to suggest specific outfit combinations using the new item
           and named pieces from the wardrobe.
        4. Return the LLM's response as a string.

    Before writing code, fill in the Tool 2 section of planning.md.
    """
    client = _get_groq_client()
    wardrobe_items = (wardrobe or {}).get("items", [])

    item_summary = (
        f"Title: {new_item.get('title', 'Unknown item')}\n"
        f"Description: {new_item.get('description', '')}\n"
        f"Category: {new_item.get('category', '')}\n"
        f"Style tags: {', '.join(new_item.get('style_tags', []))}\n"
        f"Size: {new_item.get('size', '')}\n"
        f"Color(s): {', '.join(new_item.get('colors', []))}\n"
        f"Brand: {new_item.get('brand') or 'unknown'}\n"
        f"Price: ${new_item.get('price', 0):.2f}\n"
        f"Platform: {new_item.get('platform', '')}"
    )

    if not wardrobe_items:
        prompt = (
            "You are a friendly thrift styling assistant. "
            "Give 1-2 concise outfit ideas and general styling advice for the item below. "
            "Focus on vibe, colors, silhouettes, and what types of pieces would pair well. "
            "Keep it practical and upbeat.\n\n"
            f"ITEM\n{item_summary}"
        )
    else:
        wardrobe_lines = []
        for idx, item in enumerate(wardrobe_items, start=1):
            wardrobe_lines.append(
                f"{idx}. {item.get('name', 'Unknown item')} | "
                f"{item.get('category', '')} | "
                f"colors: {', '.join(item.get('colors', []))} | "
                f"style: {', '.join(item.get('style_tags', []))}"
            )

        prompt = (
            "You are a friendly thrift styling assistant. "
            "Suggest 1-2 complete outfits using the new thrifted item and specific pieces from the wardrobe. "
            "Be concrete: name the exact wardrobe items and explain why they work together. "
            "Keep the response readable and concise.\n\n"
            f"NEW ITEM\n{item_summary}\n\n"
            f"WARDROBE\n" + "\n".join(wardrobe_lines)
        )

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "You help users style thrifted fashion finds."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.7,
    )
    content = response.choices[0].message.content or ""
    return content.strip()


# ── Tool 3: create_fit_card ───────────────────────────────────────────────────

def create_fit_card(outfit: str, new_item: dict) -> str:
    """
    Generate a short, shareable outfit caption for the thrifted find.

    Args:
        outfit:   The outfit suggestion string from suggest_outfit().
        new_item: The listing dict for the thrifted item.

    Returns:
        A 2–4 sentence string usable as an Instagram/TikTok caption.
        If outfit is empty or missing, return a descriptive error message
        string — do NOT raise an exception.

    The caption should:
    - Feel casual and authentic (like a real OOTD post, not a product description)
    - Mention the item name, price, and platform naturally (once each)
    - Capture the outfit vibe in specific terms
    - Sound different each time for different inputs (use higher LLM temperature)

    TODO:
        1. Guard against an empty or whitespace-only outfit string.
        2. Build a prompt that gives the LLM the item details and the outfit,
           and asks for a caption matching the style guidelines above.
        3. Call the LLM and return the response.

    Before writing code, fill in the Tool 3 section of planning.md.
    """
    if not outfit or not outfit.strip():
        return "Unable to create a fit card because the outfit suggestion is empty."

    client = _get_groq_client()
    caption_prompt = (
        "Write a casual, authentic 2-4 sentence social caption for a thrifted OOTD post. "
        "Mention the item name, price, and platform exactly once each, naturally woven into the caption. "
        "Capture the outfit vibe with specific style language, and keep it sounding human rather than promotional. "
        "Make it feel fresh and varied.\n\n"
        f"ITEM NAME: {new_item.get('title', 'Unknown item')}\n"
        f"PRICE: ${new_item.get('price', 0):.2f}\n"
        f"PLATFORM: {new_item.get('platform', 'unknown')}\n"
        f"OUTFIT: {outfit.strip()}"
    )

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "You write concise, stylish social captions."},
            {"role": "user", "content": caption_prompt},
        ],
        temperature=1.0,
    )
    content = response.choices[0].message.content or ""
    return content.strip()
