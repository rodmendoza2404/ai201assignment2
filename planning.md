# FitFindr — planning.md

> Complete this document before writing any implementation code.
> Your spec and agent diagram are what you'll use to direct AI tools (Claude, Copilot, etc.) to generate your implementation — the more specific they are, the more useful the generated code will be.
> Your planning.md will be reviewed as part of your submission.
> Update it before starting any stretch features.

---

## Tools

List every tool your agent will use. For each tool, fill in all four fields.
You must have at least 3 tools. The three required tools are listed — add any additional tools below them.

### Tool 1: search_listings

**What it does:**
<!-- Describe what this tool does in 1–2 sentences -->
Searches the 40-item mock listings dataset for secondhand pieces that match the user's keywords, with optional size and price filters, and returns them ranked by relevance (best match first).

**Input parameters:**
<!-- List each parameter, its type, and what it represents -->
- `description` (str): Free-text keywords describing the item, e.g. `"vintage graphic tee"`. Tokenized and scored against each listing's title, style_tags, category, description, colors, and brand.
- `size` (str): `size` (str | None): Size to filter by, e.g. `"M"` or `"8"`. Case-insensitive; matches against size tokens so `"M"` matches `"S/M"` and `"M/L"`, and `"One Size"` items always match. `None` skips size filtering.
- `max_price` (float): Inclusive price ceiling. A listing is kept only if `price <= max_price`. 

**What it returns:**
<!-- Describe the return value — what fields does a result contain? -->
matching listing dicts sorted by descending relevance score (ties broken by lower price). Each dict has the full listing fields: `id`, `title`, `description`, `category`, `style_tags` (list), `size`, `condition`, `price` (float), `colors` (list), `brand`, `platform`. Listings whose keyword score is 0 are dropped. Returns `[]` (never raises) when nothing matches.

**What happens if it fails or returns nothing:**
<!-- What should the agent do if no listings match? -->
Returns an empty list. The planning loop detects the empty list, sets a specific error message in the session ("No listings matched … try removing the size/price filter or different keywords"), and stops — it does **not** call `suggest_outfit` with empty input.

---

### Tool 2: suggest_outfit

**What it does:**
<!-- Describe what this tool does in 1–2 sentences -->
Given the thrifted item and the user's wardrobe, asks the LLM to propose one or two complete, specific outfits that pair the new piece with named wardrobe items.

**Input parameters:**
<!-- List each parameter, its type, and what it represents -->
- `new_item` (dict): A listing dict from `search_listings` (the item being considered). Its `title`, `category`, `colors`, and `style_tags` are formatted into the prompt.
- `wardrobe` (dict): A wardrobe dict with an `items` key — a list of `{id, name, category, colors, style_tags, notes}` dicts. May be empty.

**What it returns:**
<!-- Describe the return value -->
A non-empty `str` containing the outfit suggestion(s). With a populated wardrobe the string references the user's actual pieces by name; with an empty wardrobe it returns general styling advice for the item.

**What happens if it fails or returns nothing:**
<!-- What should the agent do if the wardrobe is empty or no outfit can be suggested? -->
If `wardrobe["items"]` is empty, it switches to a "general styling advice" prompt instead of crashing. If the LLM call itself raises (network/API error), it is caught and a useful fallback string is returned describing how to style the item generically, so the agent stays usable.
---

### Tool 3: create_fit_card

**What it does:**
<!-- Describe what this tool does in 1–2 sentences -->
Turns the outfit suggestion plus the item details into a short, casual, shareable caption — the kind of thing you'd put under an OOTD post.

**Input parameters:**
<!-- List each parameter, its type, and what it represents -->
- `outfit` (str): The outfit suggestion string from `suggest_outfit`.
- `new_item` (dict): The listing dict, used so the caption can mention the item name, price, and platform.
**What it returns:**
<!-- Describe the return value -->
A 2–4 sentence `str` caption. Uses a high LLM temperature (~0.95) so repeated calls on the same input produce different captions.

**What happens if it fails or returns nothing:**
<!-- What should the agent do if the outfit data is incomplete? -->
If `outfit` is empty or whitespace-only, it returns a descriptive error string (`"Can't make a fit card without an outfit suggestion — …"`) **before** calling the LLM, rather than raising. If the LLM call raises, the error is caught and a fallback caption string is returned.

---

### Additional Tools (if any)

<!-- Copy the block above for any tools beyond the required three -->
`parse_query(query)` — a lightweight helper inside `agent.py` (not an LLM tool).
Uses regex to extract `max_price` (`under $30`, `below 25`, `$40`), `size`
(`size M`, `size 8`), and a cleaned `description` (the query with the price/size
phrases stripped). Kept rule-based so parsing is deterministic, fast, and free
of API dependence. Documented here for completeness.

---

## Planning Loop

**How does your agent decide which tool to call next?**
<!-- Describe the logic your planning loop uses. What does it look at? What conditions change its behavior? How does it know when it's done? -->
The loop is a guarded linear pipeline whose key branch is on the search result.
 
1. `parse_query(query)` → `session["parsed"] = {description, size, max_price}`.
2. `search_listings(**parsed)` → `session["search_results"]`.
   - **Branch A — `search_results == []`:** set `session["error"]` to a helpful
     "broaden your search" message and `return session` immediately. The loop
     terminates here; `suggest_outfit` and `create_fit_card` are never called.
   - **Branch B — results found:** `session["selected_item"] = search_results[0]`
     (top-ranked) and continue.
3. `suggest_outfit(selected_item, wardrobe)` → `session["outfit_suggestion"]`.
   Internally this branches again on whether `wardrobe["items"]` is empty
   (specific vs. general advice).
4. `create_fit_card(outfit_suggestion, selected_item)` → `session["fit_card"]`.
   Internally guards against an empty outfit string.
5. `return session`.

The agent's behaviour therefore differs by input: an impossible query exits at
step 2 with only an error set; a valid query runs all three tools; an empty
wardrobe runs all three but step 3 takes its general-advice branch. The tools
are not called unconditionally , step 2 gates everything after it.

---

## State Management

**How does information from one tool get passed to the next?**
<!-- Describe how your agent stores and accesses state within a session. What data is tracked? How is it passed between tool calls? -->

A single `session` dict (created by `_new_session`) is the one source of truth
for the interaction. It carries: `query`, `parsed`, `search_results`,
`selected_item`, `wardrobe`, `outfit_suggestion`, `fit_card`, and `error`.
 
Each tool reads what it needs from the session and writes its result back into
the session before the next tool runs. The output of `search_listings` is stored
as `selected_item` and passed directly into `suggest_outfit`; the output of
`suggest_outfit` is stored as `outfit_suggestion` and passed directly into
`create_fit_card`. The user never re-enters anything between steps — the item
found in step 2 is the exact same dict handed to step 3. The Gradio layer reads
the finished session and maps `selected_item`, `outfit_suggestion`, and
`fit_card` (or `error`) to the three output panels.

---

## Error Handling

For each tool, describe the specific failure mode you're handling and what the agent does in response.

| Tool | Failure mode | Agent response |
|------|-------------|----------------|
| search_listings | No results match the query | Returns `[]`; the loop sets `session["error"]` = "No listings matched '<desc>' (size=<size>, max=$<price>). Try removing the size or price filter, or using broader keywords." and stops before calling the other tools. |
| suggest_outfit | Wardrobe is empty (`items == []`) | Detects the empty wardrobe and calls the LLM with a general-styling prompt, returning broad advice ("works with high-waisted denim, layer over a fitted base…") instead of crashing. LLM/network errors are caught and a generic styling fallback string is returned. |
| create_fit_card | Outfit input is missing or incomplete | Returns a descriptive string ("Can't create a fit card without an outfit suggestion — run suggest_outfit first.") before any LLM call. LLM/network errors are caught and a simple fallback caption is returned. |

---

## Architecture

<!-- Draw a diagram of your agent showing how the components connect:
     User input → Planning Loop → Tools (search_listings, suggest_outfit, create_fit_card)
                                                                          ↕
                                                                   State / Session
     Show what triggers each tool, how state flows between them, and where error paths branch off.
     Use ASCII art or a Mermaid diagram (https://mermaid.js.org/syntax/flowchart.html).
     Do NOT embed an image — graders need to read your diagram directly in the file;
     an embedded image or screenshot cannot be evaluated.
     You'll share this diagram with an AI tool when asking it to implement
     the planning loop and each individual tool. -->

---
 
```
User query (+ wardrobe choice)
    │
    ▼
parse_query(query)  ──►  session["parsed"] = {description, size, max_price}
    │
    ▼
Planning Loop (run_agent) ──────────────────────────────────────────────┐
    │                                                                    │
    ├─► search_listings(description, size, max_price)                    │
    │       │ results == []                                              │
    │       ├──► session["error"] = "No listings found… broaden search"  │
    │       │     return session  ──────────────────────────────► [END]  │
    │       │                                                            │
    │       │ results == [item, ...]                                     │
    │       ▼                                                            │
    │   session["selected_item"] = results[0]                           │
    │       │                                                            │
    ├─► suggest_outfit(selected_item, wardrobe)                          │
    │       │  (empty wardrobe → general-advice branch)                 │
    │       ▼                                                            │
    │   session["outfit_suggestion"] = "..."                            │
    │       │                                                            │
    └─► create_fit_card(outfit_suggestion, selected_item)               │
            │  (empty outfit → error-string guard)                      │
            ▼                                                            │
        session["fit_card"] = "..."                                     │
            │                                                            │
            ▼                                                            │
        return session ◄──── error path also returns here ──────────────┘
            │
            ▼
   Gradio maps session → [listing panel] [outfit panel] [fit-card panel]
                          (error → shown in listing panel, others blank)
```
 

## AI Tool Plan

<!-- For each part of the implementation below, describe:
     - Which AI tool you plan to use (Claude, Copilot, ChatGPT, etc.)
     - What you'll give it as input (which sections of this planning.md, your agent diagram)
     - What you expect it to produce
     - How you'll verify the output matches your spec before moving on

     "I'll use AI to help me code" is not a plan.
     "I'll give Claude my Tool 1 spec (inputs, return value, failure mode) and ask it to implement
     search_listings() using load_listings() from the data loader — then test it against 3 queries
     before trusting it" is a plan. -->

**Milestone 3 — Individual tool implementations:**
I'll use **Claude**. For `search_listings` I'll paste the Tool 1 block above
(inputs, return value, failure mode) plus the listing field list and ask Claude
to implement it on top of `load_listings()`, scoring keyword overlap against
title/style_tags/description and dropping zero-score items. Before trusting it I
verify it (a) filters on all three params, (b) returns `[]` (not an exception)
for an impossible query, and (c) sorts by relevance — tested with the three
pytest cases plus the 4 example queries. For `suggest_outfit` and
`create_fit_card` I'll give Claude the Tool 2 / Tool 3 blocks and the Groq model
name, asking for an empty-wardrobe branch and an empty-outfit guard
respectively, then verify each failure branch returns a non-empty string and
never raises.
 
**Milestone 4 — Planning loop and state management:**
I'll give Claude the Architecture diagram and the Planning Loop + State
Management sections, and ask it to implement `run_agent()` filling the existing
`session` dict. Before running, I verify it branches on the empty
`search_results` (early return, no downstream calls) and writes each tool's
output into the session before the next call. I confirm with `python agent.py`
that the happy path populates all fields and the no-results path leaves
`fit_card` as `None` with `error` set.

---

## A Complete Interaction (Step by Step)

Write out what a full user interaction looks like from start to finish — tool call by tool call. Use a specific example query.

**Example user query:** "I'm looking for a vintage graphic tee under $30. I mostly wear baggy jeans and chunky sneakers. What's out there and how would I style it?"


**Step 1:**
<!-- What does the agent do first? Which tool is called? With what input? -->
parse_query:** extracts `max_price = 30.0`, `size = None`,
`description = "vintage graphic tee i mostly wear baggy jeans and chunky sneakers …"`
(price phrase stripped). Stored in `session["parsed"]`.

**Step 2:**
<!-- What happens next? What was returned from step 1? What tool is called now? -->
search_listings("…vintage graphic tee…", None, 30.0):** scores all
listings, drops price > $30 and zero-score items, returns the ranked list.
`selected_item = results[0]` (a vintage/graphic tee such as the Faded Grey
Vintage Band Tee, ~$22, depop). Stored in `session["search_results"]` and
`session["selected_item"]`. (Non-empty → proceed.)

**Step 3:**
<!-- Continue until the full interaction is complete -->
search_listings("…vintage graphic tee…", None, 30.0):** scores all
listings, drops price > $30 and zero-score items, returns the ranked list.
`selected_item = results[0]` (a vintage/graphic tee such as the Faded Grey
Vintage Band Tee, ~$22, depop). Stored in `session["search_results"]` and
`session["selected_item"]`. (Non-empty → proceed.)

**Step 4:**
create_fit_card(outfit_suggestion, selected_item). LLM returns a caption like "thrifted this faded band tee off depop for $22 made for my baggy jeans — full look in stories." Stored in `session["fit_card"]`.
 

**Final output to user:**
<!-- What does the user actually see at the end? -->
the three Gradio panels show the listing details, the outfit idea, and the fit card. (On the no-results path, the listing panel shows the error message and the other two stay blank.)
