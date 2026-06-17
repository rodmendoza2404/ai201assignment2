# FitFindr — Starter Kit

This starter kit contains everything you need to begin Project 2.

## What's Included

```
ai201-project2-fitfindr-starter/
├── data/
│   ├── listings.json          # 40 mock secondhand listings
│   └── wardrobe_schema.json   # Wardrobe format + example wardrobe
├── utils/
│   └── data_loader.py         # Helper functions for loading the data
├── planning.md                # Your planning template — fill this out first
└── requirements.txt           # Python dependencies
```

## Setup

**macOS / Linux:**
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows:**
```bash
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
```

Set your Groq API key in a `.env` file (get a free key at [console.groq.com](https://console.groq.com)):
```
GROQ_API_KEY=your_key_here
```

## The Mock Listings Dataset

`data/listings.json` contains 40 mock secondhand listings across categories (tops, bottoms, outerwear, shoes, accessories) and styles (vintage, y2k, grunge, cottagecore, streetwear, and more).

Each listing has: `id`, `title`, `description`, `category`, `style_tags`, `size`, `condition`, `price`, `colors`, `brand`, and `platform`.

Load it with:
```python
from utils.data_loader import load_listings
listings = load_listings()
```

## The Wardrobe Schema

`data/wardrobe_schema.json` defines the format your agent uses to represent a user's existing wardrobe. It includes:

- `schema`: field definitions for a wardrobe item
- `example_wardrobe`: a sample wardrobe with 10 items you can use for testing
- `empty_wardrobe`: a starting template for a new user

Load an example wardrobe with:
```python
from utils.data_loader import get_example_wardrobe
wardrobe = get_example_wardrobe()
```

## Tool Inventory

Your README submission must document each tool's name, inputs, and return value. **These must exactly match your actual function signatures in `tools.py`.** Your documented interfaces will be checked against your actual function signatures in `tools.py` — if the parameter count or types contradict what's in the code, you may not receive full credit for that tool.

---

## Interaction Walkthrough

<!-- Walk through a complete interaction step by step: natural language query → each tool call (and why) → final fit card.
     Walk through this carefully — it's how graders follow your agent's reasoning without a live demo.
     Use a specific example — do not leave this as a template. -->

**User query:** "I want a vintage band tee under $30, size L. I mostly wear baggy jeans and chunky boots."

**Step 1 — Tool called:**
- Tool: `search_listings`
- Input: `search_listings(description="vintage band tee", size="L", max_price=30.0)` — `parse_query()` first pulls `max_price=30.0` and `size="L"` out of the raw query and leaves `"vintage band tee"` as the description.
- Why this tool: nothing can be styled or captioned until we have a concrete item, so the loop always searches first. The result of this call is the branch point that decides whether the rest of the workflow runs.
- Output: a relevance-ranked `list[dict]` of matching listings. The top result is `Vintage Band Tee — Faded Grey` ($19, depop, size L, condition fair, tags: vintage / grunge / band tee / graphic tee / streetwear). The list is non-empty, so the loop stores `session["selected_item"] = results[0]` and proceeds.

**Step 2 — Tool called:**
- Tool: `suggest_outfit`
- Input: `suggest_outfit(new_item=<the Faded Grey band tee dict from Step 1>, wardrobe=<example wardrobe>)` — the exact item dict from Step 1 is passed straight through via the session; the user never re-enters it.
- Why this tool: now that an item exists, the agent figures out how to wear it using the pieces the user already owns. It runs only because Step 1 returned results.
- Output: a styling string, e.g. *"Pair the faded band tee with your baggy straight-leg jeans and black combat boots for an easy grunge look — half-tuck the front hem so the silhouette doesn't read boxy, and throw your vintage black denim jacket over the top when it's cooler."* Stored in `session["outfit_suggestion"]`.

**Step 3 — Tool called:**
- Tool: `create_fit_card`
- Input: `create_fit_card(outfit=<the suggestion string from Step 2>, new_item=<the band tee dict>)` — both the outfit text and the item flow in from the session.
- Why this tool: it converts the styling advice into a short, shareable caption — the final deliverable the user actually posts. It runs only after a valid outfit exists.
- Output: a 2–4 sentence caption (high temperature, so it varies each run), e.g. *"thrifted this faded grey band tee off depop for $19 and it's already in heavy rotation 🖤 styled it with my baggy jeans + combat boots for that easy grunge vibe — full fit in my stories."* Stored in `session["fit_card"]`.

**Final output to user:** the three UI panels populate — the listing details (Faded Grey band tee, $19, depop, size L), the outfit idea from Step 2, and the fit-card caption from Step 3. On the no-results path the listing panel instead shows the error message and the other two panels stay blank.

---

## Error Handling and Fail Points

<!-- For each tool, describe the specific failure mode and what your agent does in response.
     This maps to the error handling section of the rubric (F5-C1). -->

| Tool | Failure mode | Agent response |
|------|-------------|----------------|
| `search_listings` | No listing matches the description / size / price (e.g. "designer ballgown size XXS under $5") | Returns an empty list `[]` instead of raising. The planning loop detects the empty result, sets `session["error"]` to a specific message ("No listings matched … try removing the size or price filter, or using broader keywords"), and returns early — `suggest_outfit` and `create_fit_card` are never called with empty input. |
| `suggest_outfit` | Wardrobe is empty (new user, `items == []`), or the LLM/network call fails | If the wardrobe is empty it switches to a general-styling prompt and returns broad advice for the item rather than crashing. Any LLM/API error is caught and a useful fallback styling string is returned, so the tool always returns a non-empty string. |
| `create_fit_card` | The `outfit` string is empty or whitespace-only, or the LLM call fails | Returns a descriptive message string ("Can't create a fit card without an outfit suggestion. Run suggest_outfit first …") *before* any LLM call. If the LLM call itself errors, it falls back to a simple caption string. Never raises. |

---

## Spec Reflection

<!-- Answer both questions with at least 2–3 sentences each. -->

**One way planning.md helped during implementation:** Writing the planning loop as explicit branches in `planning.md` — "after `search_listings`, if the result is empty set an error and return early, otherwise set `selected_item = results[0]` and continue" — meant the `run_agent()` function was almost a direct transcription of the spec. The single most important behavior in the rubric, the early return on no results, was decided on paper before I wrote any code, so I never had to retrofit it or untangle a version that called all three tools unconditionally.

**One divergence from your spec, and why:** My spec treated each tool's failure as a single case (e.g. "suggest_outfit handles the empty wardrobe"). In the actual implementation I split each LLM tool's error handling into two layers: the documented input-based branch (empty wardrobe / empty outfit) *plus* a `try/except` around the LLM call that returns a sensible fallback string on any network or API error. The spec didn't separate "bad input" from "the API is down," but because the free-tier endpoint can fail intermittently, that second layer turned out to be necessary to keep the agent usable instead of crashing mid-interaction.

---

## Where to Start

1. **Read `planning.md` and fill it out before writing any code.**
2. Verify the data loads correctly by running `python utils/data_loader.py`.
3. Build and test each tool individually before connecting them through your planning loop.

Your implementation files go in this same directory. There's no required file structure for your agent code — organize it however makes sense for your design.