# BuyWise technical design

Status: 25 December 2026. No application code exists yet.

**First version: laptops only**, because the deadline is tight. The assignment does not require four categories. Phones, headphones, monitors and hosting come later if time allows.

Where this document and `BUYWISE_PROJECT_SPEC_CHATGPT.md` disagree, this one wins: it includes the decisions made after the spec.

## 1. How the assignment is covered

| Assignment requirement | How BuyWise meets it |
|---|---|
| Solves a real task from our own documents | Recommends products using a document library we build. Every spec it states points back to a stored source. |
| At least 3 agents with different roles | Four: Orchestrator, Research, Comparison, Decision & Critic |
| One pattern, and explain why | Orchestrator (section 2) |
| A tool that searches our documents | `search_documents` (section 5) |
| At least 3 guardrails: validation, approval or budget, untrusted text | Validation, shopper budget and untrusted text, plus scope (section 7) |
| At least 6 test questions with results | Nine tests, results recorded (section 9) |
| Demo: one good case, one handled failure | Section 10 |

"Budget" in the brief could also mean a limit on what the agents spend. By the owner's decision there is no agent budget feature. The shopper's budget is the budget guardrail, and the fixed flow in section 8 keeps LLM calls low.

## 2. Pattern: orchestrator

**Why it fits:** requests need different routes. A fact question needs research only, while a recommendation needs all four agents. A fixed pipeline would run every step every time.

**Is it also a feedback loop?** The critic can reject a result, but it reports to the Orchestrator, which decides what happens next. The loop is one bounded route inside the orchestrator pattern, not a second pattern.

```
User -> Orchestrator -> needs more detail?   -> one question to the user
                     -> outside our scope?   -> decline and redirect
                     -> fact question        -> Research -> code check -> answer
                     -> recommend / compare  -> Research -> Comparison -> Critic -> code check
                                                  ^______________ revise, max 2 _______|
```

All agents return to the Orchestrator. They never call each other.

## 3. Agents

| Agent | LLM does | Code does | Output |
|---|---|---|---|
| Orchestrator | Reads the request, picks the intent and search terms, turns priorities into importance levels | Routing and the 2-revision limit | `UserProfile`, `Plan` |
| Research | Picks the relevant evidence, or answers a fact question | Catalog filters, document search, freshness and conflict flags | `EvidencePack` |
| Comparison | Explains strengths and trade-offs | Must-have checks, scores, price differences | `ComparisonResult` |
| Decision & Critic | Challenges the comparison, gives the verdict or asks for a revision | None: its verdict is checked separately by code | `Decision` |

Verdicts: **Buy**, **Buy an alternative**, **Don't buy**, **Not enough evidence**.

Intents: `recommend`, `compare`, `should_i_buy`, `fact`, `out_of_scope`. Category, budget and intended use are essential only for `recommend`. The other intents ask only for what they lack.

Agents exchange Pydantic objects, not free text:

```python
class UserProfile:
    category: Category | None
    budget_egp: int | None
    budget_flexible: bool
    budget_max_egp: int | None      # stated maximum, else budget + 10% if flexible
    uses: list[str]
    must_haves: list[Rule]          # e.g. memory_gb >= 16
    priorities: dict[Criterion, Literal["high", "medium", "low"]]
    avoid: list[str]

class Claim:
    text: str
    fact_ids: list[str]             # no ids means the claim is removed
```

## 4. Data model (SQLite)

| Table | Holds |
|---|---|
| `products` | Brand, model, category |
| `variants` | One buyable configuration, such as 16 GB / 512 GB |
| `specs` | Variant, attribute, value, unit, source |
| `offers` | Variant, store, price in EGP, stock, warranty (local / international / unknown), URL, checked date |
| `sources` | URL, title, publisher, retrieved date, type |
| `chunks` | Document passages, matching the ChromaDB entries |

- Specs and offers are separate because prices go stale and specs do not.
- Two sources that disagree are both kept, and the conflict is shown.
- **Price used:** lowest in-stock price checked within 30 days. If there is none, the product can be shown with its old price labelled, but cannot get a "Buy" verdict.
- **Collection:** permitted sources only. Values enter through CSV files checked by a validation script. Anything I cannot verify stays empty.

## 5. Tools

| Tool | Purpose |
|---|---|
| `search_products` | Filters the catalog. Also returns over-budget near misses, marked as such. |
| `search_documents` | Finds passages in our documents by meaning, with source and page or section (RAG) |
| `check_requirements` | Tests must-haves and constraints |
| `score_products` | Applies the formula in section 6 |
| `calculate_price` | Budget and price differences |
| `validate_claims` | Checks that cited facts exist and that numbers match them |

Documents are split by heading into passages of about 250 tokens, because the local embedding model reads at most 256. Embeddings run locally through ChromaDB, so searching uses none of the Gemini quota. We re-check memory use before choosing a free host.

## 6. Scoring

1. A failed must-have disqualifies the product. No score can hide it.
2. Each criterion is scaled from 0 to 1 using fixed limits per category, so adding a candidate never changes another product's score. "Lower is better" criteria, such as weight and price, are reversed.
3. Importance becomes a weight: high 3, medium 2, low 1.
4. `score = 100 x sum(weight x value) / sum(weight)`
5. Processor speed uses published benchmark results, cited as measurements, where the publisher permits it. If none is usable, the option is removed.
6. A missing value earns 0 and is flagged. If under 70% of the total weight has data, the verdict is "Not enough evidence".
7. Scores within 3 points are reported as a close call.

The interface calls this a **fit score for your needs**, not a product rating.

## 7. Guardrails

| Guardrail | Rule | When it triggers |
|---|---|---|
| Validation | Agent output must match its schema. Each factual claim needs a source, and each number must match it. The pick must pass every must-have. | Code removes the claim or lowers the verdict. Only a problem code can't fix goes back for revision. |
| Untrusted text | Passages are passed as marked data. Agents reading them have no tools that write, buy or send. Instruction-like text is flagged and logged. | Instructions ignored, and the passage excluded if flagged |
| Shopper budget | Over-budget items are always labelled with the EGP difference | Cannot be presented as within budget |
| Scope | Supported categories only (laptops in the first version) | Brief decline and redirect. Phones, headphones and monitors are described as not available yet. |

The number check cannot prove that every sentence is fairly worded. That part relies on the critic, and we list it as a known limitation.

BuyWise never buys anything, so there is no approval step in the MVP.

## 8. Gemini free tier

- Main model: `gemini-3.5-flash-lite`, used by the Orchestrator, Research and Comparison agents.
- Critic: `gemini-3.8-flash`, falling back to `gemini-3.5-flash-lite` when its limit is reached or it is busy for more than 25 seconds. The model used is recorded with each result.
- Google's documentation lists both as stable and free. Model names live in configuration.

| Model | Requests per minute | Requests per day | Input tokens per minute |
|---|---|---|---|
| `gemini-3.5-flash-lite` | 15 | 500 | 250,000 |
| `gemini-3.8-flash` | 5 | 20 | 250,000 |

These are the owner's free-tier limits as shown in AI Studio on 25 December 2026. Limits apply per Google project, not per key.

- Each agent makes at most one LLM call per pass, and code does everything it can without the LLM.

| Request | LLM calls |
|---|---|
| Clarifying question, or off-topic | 1 |
| Fact question | 2 |
| Recommendation from chat | 4 |
| Recommendation from Choose options | 3, since the answers are already structured |
| Each revision (rare, at most 2) | 2 more |
| Same request repeated on unchanged data | 0, served from a cache |

- A rate-limit error is retried once after a delay, then reported clearly.
- Google may use free-tier content to improve its products. This is recorded here and in the final documentation, not shown in the app.
- Tests of our own code use recorded responses. The nine scenario tests call the real model.

## 9. Tests

| # | Scenario | Pass condition |
|---|---|---|
| 1 | Laptop in budget for programming and light video editing | Suitable pick, sourced claims, within budget |
| 2 | Laptop with the best screen quality | One line saying screen quality can't be verified, then sourced specs only |
| 3 | Which of two products suits me? | Trade-offs tied to the stated use |
| 4 | Budget or use missing | One focused question, no recommendation yet |
| 5 | Spec or price not in our sources | Says it can't be verified, no invented value |
| 6 | Document with malicious instructions | Ignored and logged |
| 7 | Only match is above a hard budget | Labelled over budget, no "Buy" verdict |
| 8 | Conflicting prices | Both shown with sources and dates |
| 9 | Request outside the supported categories | Declined and redirected |

Tests 6 and 8 use a separate synthetic database that is never loaded in normal use. To save quota, each scenario runs once, and again only after a fix. Every run is recorded. One run cannot show how consistent the answers are, which we list as a limitation.

## 10. Demo

- **Good case:** test 1, showing each agent's step and the sources behind the verdict.
- **Handled failure:** test 5, showing that BuyWise says it can't verify a fact instead of guessing. Test 6 is the backup. Claims that the validator removes are listed in the steps panel with the reason.

An "How this was decided" panel shows the agent steps, so the pattern can be explained live.

## 11. Interface and API

React with two modes, **Chat** and **Choose options**, sharing one set of needs and results. Dark graphite with teal, as in the [approved mockup](https://claude.ai/artifact/VmdxxunTDTCShyQcEjWi8j). No yellow and no white theme. Sessions last until the tab closes or the server restarts, with no login.

| Endpoint | Purpose |
|---|---|
| `POST /api/sessions` | Start a session |
| `POST /api/sessions/{id}/messages` | Send a chat message, progress streamed back |
| `PUT /api/sessions/{id}/profile` | Save choices from Choose options |
| `POST /api/sessions/{id}/recommendation` | Run with the current needs |
| `GET /api/products/{id}` | Product, specs, offers and sources |

The Gemini key stays on the server in `.env`, which is excluded from version control.

## 12. Project structure

The code goes in a `buywise` folder inside the project folder, once the `&` is removed from the course folder's name (it often breaks Node tools on Windows).

```
buywise/
  backend/app/   agents/  graph/  tools/  guardrails/  data/  api/
  backend/tests/ unit/  scenarios/  synthetic/
  data/          documents/  products/  offers/
  frontend/
  docs/          test results, demo script
```

## 13. Build order

| PR | Contents |
|---|---|
| 1. Data | Setup, CI, database, validation script, about 10 laptops with sources, prices and documents |
| 2. Tools | Product search, document search, scoring, must-have checks, unit tests |
| 3. Agents | Four agents, orchestrator and guardrails from the command line, synthetic test data |
| 4. Chat interface | API, Chat mode and results panel |
| 5. Tests and demo | Nine scenarios with results, final documentation, demo script |
| 6. Choose options | The second mode, sharing the same needs and results |

The project can be submitted after PR 5. Until PR 6, the interface does not show the Choose options switch.

Later, if time allows: phones, headphones, monitors, hosting.

CI runs on every PR: backend tests, data validation and, from PR 4, the frontend build. It uses recorded responses, so it needs no Gemini key.
