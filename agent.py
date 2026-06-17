"""
agent.py

The FitFindr planning loop. Orchestrates the three tools in response to a
natural language user query, passing state between them via a session dict.

Complete tools.py and test each tool in isolation before implementing this file.

Usage (once implemented):
    from agent import run_agent
    from utils.data_loader import get_example_wardrobe

    result = run_agent(
        query="vintage graphic tee under $30, size M",
        wardrobe=get_example_wardrobe(),
    )
    print(result["fit_card"])
    print(result["error"])   # None on success
"""

from tools import search_listings, suggest_outfit, create_fit_card


# ── session state ─────────────────────────────────────────────────────────────

def _new_session(query: str, wardrobe: dict) -> dict:
    """
    Initialize and return a fresh session dict for one user interaction.

    The session dict is the single source of truth for everything that happens
    during a run — it stores the original query, parsed parameters, tool results,
    and any error that caused early termination.

    You may add fields to this dict as needed for your implementation.
    """
    return {
        "query": query,              # original user query
        "parsed": {},                # extracted description / size / max_price
        "search_results": [],        # list of matching listing dicts
        "selected_item": None,       # top result, passed into suggest_outfit
        "wardrobe": wardrobe,        # user's wardrobe dict
        "outfit_suggestion": None,   # string returned by suggest_outfit
        "fit_card": None,            # string returned by create_fit_card
        "error": None,               # set if the interaction ended early
    }


# ── planning loop ─────────────────────────────────────────────────────────────

def run_agent(query: str, wardrobe: dict) -> dict:
    """
    Main agent entry point. Runs the FitFindr planning loop for a single
    user interaction and returns the completed session dict.

    Args:
        query:    Natural language user request
                  (e.g., "vintage graphic tee under $30, size M")
        wardrobe: User's wardrobe dict — use get_example_wardrobe() or
                  get_empty_wardrobe() from utils/data_loader.py

    Returns:
        The session dict after the interaction completes. Check session["error"]
        first — if it is not None, the interaction ended early and the other
        output fields (outfit_suggestion, fit_card) will be None.

    TODO — implement this function using the planning loop you designed in planning.md:

        Step 1: Initialize the session with _new_session().

        Step 2: Parse the user's query to extract a description, size, and
                max_price. You can use regex, string splitting, or ask the LLM
                to parse it — document your choice in planning.md.
                Store the result in session["parsed"].

        Step 3: Call search_listings() with the parsed parameters.
                Store results in session["search_results"].
                If no results: set session["error"] to a helpful message and
                return the session early. Do NOT proceed to suggest_outfit
                with empty input.

        Step 4: Select the item to use (e.g., the top result).
                Store it in session["selected_item"].

        Step 5: Call suggest_outfit() with the selected item and wardrobe.
                Store the result in session["outfit_suggestion"].

        Step 6: Call create_fit_card() with the outfit suggestion and selected item.
                Store the result in session["fit_card"].

        Step 7: Return the session.

    Before writing code, complete the Planning Loop and State Management sections
    of planning.md — your implementation should match what you described there.
    """
    session = _new_session(query, wardrobe)

    # Step 1 — guard against an empty query
    if not query or not query.strip():
        session["error"] = (
            "Please describe what you're looking for (e.g. 'vintage denim jacket under $40')."
        )
        return session

    # Step 2 — parse query into description, size, and max_price using
    # deterministic string processing (keeps the planning loop fast and stable).
    text = query.strip()
    working = text

    # max_price patterns: "under $30", "below 25", "$40", "30 dollars"
    max_price = None
    price_markers = ["under", "below", "less than", "max", "up to", "<="]
    lowered = working.lower()
    price_start = -1
    for marker in price_markers:
        idx = lowered.find(marker)
        if idx != -1 and (price_start == -1 or idx < price_start):
            price_start = idx
    if price_start != -1:
        after = working[price_start:]
        digits = []
        seen_digit = False
        for ch in after:
            if ch.isdigit() or ch == ".":
                digits.append(ch)
                seen_digit = True
            elif seen_digit:
                break
        if digits:
            try:
                max_price = float("".join(digits))
            except ValueError:
                max_price = None
        if max_price is not None:
            working = working[:price_start] + working[price_start + len(after):]
    else:
        # direct price like "$30" or "30 dollars"
        dollar_idx = working.find("$")
        if dollar_idx != -1:
            after = working[dollar_idx + 1 :]
            digits = []
            for ch in after:
                if ch.isdigit() or ch == ".":
                    digits.append(ch)
                else:
                    break
            if digits:
                try:
                    max_price = float("".join(digits))
                    working = working.replace(f"${''.join(digits)}", "", 1)
                except ValueError:
                    max_price = None

    # size: "size M", "size 8", or a standalone size token
    size = None
    lowered = working.lower()
    if "size" in lowered:
        idx = lowered.find("size")
        after = working[idx + len("size") :].strip()
        token = ""
        for ch in after:
            if ch.isalnum() or ch in {".", "/"}:
                token += ch
            elif token:
                break
        if token:
            size = token.upper()
            working = working[:idx] + working[idx + len("size") + len(token) :]
    else:
        for raw_tok in working.replace(",", " ").replace(".", " ").split():
            tok = raw_tok.strip()
            if tok.lower() in {"xs", "s", "m", "l", "xl", "xxl"}:
                size = tok.upper()
                working = working.replace(tok, "", 1)
                break

    # description: leftover text, cleaned up
    description = " ".join(working.replace(",", " ").split()).strip(" ,.-")
    if not description:
        description = text

    session["parsed"] = {
        "description": description,
        "size": size,
        "max_price": max_price,
    }

    # Step 3 — search listings
    session["search_results"] = search_listings(
        description=description,
        size=size,
        max_price=max_price,
    )

    if not session["search_results"]:
        size_part = f", size {size}" if size else ""
        price_part = f" under ${max_price:.0f}" if max_price is not None else ""
        session["error"] = (
            f'No listings matched "{description}"{size_part}{price_part}. '
            "Try broader keywords or remove one filter."
        )
        return session

    # Step 4 — select the top-ranked item
    session["selected_item"] = session["search_results"][0]

    # Step 5 — suggest an outfit
    session["outfit_suggestion"] = suggest_outfit(
        new_item=session["selected_item"],
        wardrobe=session["wardrobe"],
    )

    # Step 6 — create a fit card
    session["fit_card"] = create_fit_card(
        outfit=session["outfit_suggestion"],
        new_item=session["selected_item"],
    )

    # Step 7 — return completed session
    return session


# ── CLI test ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    from utils.data_loader import get_example_wardrobe, get_empty_wardrobe

    print("=== Happy path: graphic tee ===\n")
    session = run_agent(
        query="looking for a vintage graphic tee under $30",
        wardrobe=get_example_wardrobe(),
    )
    if session["error"]:
        print(f"Error: {session['error']}")
    else:
        print(f"Found: {session['selected_item']['title']}")
        print(f"\nOutfit: {session['outfit_suggestion']}")
        print(f"\nFit card: {session['fit_card']}")

    print("\n\n=== No-results path ===\n")
    session2 = run_agent(
        query="designer ballgown size XXS under $5",
        wardrobe=get_example_wardrobe(),
    )
    print(f"Error message: {session2['error']}")
