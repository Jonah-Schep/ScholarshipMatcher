# ScholarMatch — Architecture (as built)

Refines the "Basic Architecture" and "Solution Mitigation" sections of the original `.qmd`. The shape is
the same — deterministic filter → fuzzy filter → scorer, with a supervisor checking each hand-off, then a
table and a chat — with the changes called out in the last section.

## Pieces

```
scrapers/ ──► ingest (scam screen + rule extraction) ──► SQLite catalog
                                                             │
Streamlit app ── profile ──► Supervisor ─────────────────────┤
     ▲                          │  1 SQL filter              │
     │                          │  2 rule checks (pass/fail/unknown)
     │                          │  3 preference filter, pre-rank, top 30 to agents (rest kept, rule-scored)
     │                          │  4 per scholarship, in parallel:
     │                          │       Extractor ─► re-check rules ─► Filter ─► Scorer ⇄ Verifier
     │                          │  5 rubric math (code) ─► MatchRun (stored, fingerprinted)
     └── ranked list, rubric, exclusions, saved, chat (ChatAgent, grounded on the stored run)
```

The HTTP API (`scholarmatch/api`, FastAPI) sits where the Streamlit app does and calls the same functions, so a
custom front end gets identical results. It runs the Supervisor as a background job and reports its progress
callback as server-sent events.

| Component | Kind | Job | Output contract |
|---|---|---|---|
| Supervisor | code | Owns control flow; gates every agent; retries with feedback; fails safe; writes the audit log | `MatchRun` |
| Extractor | LLM | Listing text → structured eligibility with a verbatim quote per field (GPA, residency, localities, levels, class years, majors, declared major, demographics, specific groups, destination college, out-of-state, minimum age, kind of college); merged with the rule-based criteria by `workers.to_criteria` | `ExtractedCriteria` |
| Filter | LLM | Catch free-text requirements the rules missed (memberships, employers, programs) | `FilterVerdict` keep / drop / uncertain |
| Scorer | LLM | Judge fit as strong / moderate / weak / none with evidence pairs; essay reuse | `ScoreJudgement` |
| Verifier | LLM (different default model from the Scorer) | Try to disprove each of the Scorer's claims against the sources; cite the text that contradicts it | `Verification` |
| Chat | LLM + 2 read-only tools | Answer follow-ups about one scholarship | text |
| Rubric | code | Turn judgements into points, estimated chance, effort, expected value | `MatchResult` |

## Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Student
    participant App as Streamlit app
    participant Sup as Supervisor (code)
    participant DB as SQLite (catalog, caches, runs)
    participant Ext as Extractor agent
    participant Fil as Filter agent
    participant Sco as Scorer agent
    participant Ver as Verifier agent
    participant Chat as Chat agent

    Student->>App: Save profile, press "Find my scholarships"
    App->>Sup: run(profile)
    Sup->>DB: fingerprint(profile, catalog, date, versions) already stored?
    alt same inputs as a previous run
        DB-->>Sup: stored MatchRun (returned unchanged)
    else new inputs
        Sup->>DB: SQL filter (scam, deadline, state/school, loans, GPA)
        DB-->>Sup: candidates + exclusion counts
        Sup->>Sup: rule checks pass/fail/unknown, preferences, pre-rank, top 30 to agents (rest kept as below_cap)
        par for each shortlisted scholarship
            loop max 2 rounds
                Sup->>Ext: listing text (redacted profile not needed)
                Ext-->>Sup: criteria + quotes
                Sup->>Sup: every hard field's quote verbatim in listing?
            end
            Sup->>Sup: merge with rule criteria (ungrounded → rule value; lists → union; rule restriction kept if the model gave none)
            Sup->>Sup: re-run rule checks with refined criteria
            loop max 2 rounds
                Sup->>Fil: listing + redacted profile
                Fil-->>Sup: keep / drop / uncertain + quote
                Sup->>Sup: a "drop" must quote the listing, else retry then fail open
            end
            loop max 2 rounds
                Sup->>Sco: listing + redacted profile (+ feedback)
                Sco-->>Sup: fit category + evidence pairs
                Sup->>Sup: quotes in listing? evidence in profile?
                Sup->>Ver: claims + sources (not the Scorer's reasoning or identity)
                Ver-->>Sup: per claim: disproved? (+ counter-quote), rating justified?
                Sup->>Sup: counter-quote in listing or profile? else ignore the objection
            end
            Sup->>Sup: rubric math (points, chance, effort, expected value)
        end
        Sup->>DB: save MatchRun + audit log
    end
    Sup-->>App: results + exclusions
    App-->>Student: short ranked list, rubric per item, "why not the others"
    loop follow-up
        Student->>Chat: question about a selected scholarship
        Chat->>DB: listing + stored rubric + history (compacted)
        Chat-->>Student: grounded answer
    end
```

## LLM / RAG issues → mitigations

| Issue (original #) | Pattern used | How it is enforced |
|---|---|---|
| 1. Student PII reaches the LLM | Data minimisation + provider choice | `redacted_view()` omits name, contact, sub-state location and demographics; those are matched locally. Essays → PII-stripped themes. Provider is swappable (`anthropic`, or any OpenAI-compatible endpoint such as an institution-hosted gateway) behind one interface. Verified by `test_no_pii_reaches_agents`. |
| 2. Hallucinated match / non-match | Deterministic-first + grounding gate + fail-open | Structured rules decide eligibility in code. An agent can only remove a scholarship with a verbatim quote of the requirement; otherwise the verdict becomes "uncertain" and the item stays, flagged. |
| 3. Missed or invented criteria; context rot on long listings | Reflexion (one feedback retry) + rule cross-check + isolation | One listing per call. Each extracted hard field (`workers.HARD_FIELDS`) needs a verbatim quote or it is sent back, then discarded in favour of the rule-based value. List fields are the union of rule and grounded LLM values; a rule-found restriction is kept when the model returns nothing, so the agent can add a grounded restriction but never silently drop one. Rule/LLM disagreements and additions are noted on the criteria. |
| 4. Non-deterministic scoring and probabilities | Categorical judgement + code-side rubric; chain-of-verification; response cache | Agents never emit numbers. The Verifier re-checks each claim independently; disagreement → feedback → retry → conservative rating. Identical inputs hit the cache, identical requests return the stored run. |
| 5. Chat context rot / forgetting its reasoning | Re-grounding every turn + persisted history + compaction + tools | The listing and the stored rubric are re-injected each turn (the agent never relies on its own earlier text); turns are saved; older turns are summarised past 8; two read-only tools fetch other matches for comparisons. |
| new: prompt injection via scraped text | Untrusted-data framing + no write tools | Listings are wrapped in tags and declared data-only; no agent has a tool that changes state. |
| new: cost blow-up on a large catalog | Lazy extraction + shortlist cap + cache | Only ≤30 scholarships per run reach agents; extraction is cached by content hash and reused across students. |
| new: checker shares the author's blind spots (design review, "10 principles") | Falsification prompt + model diversity + held-out check + visible dissent | The Verifier is asked for the strongest evidence each claim is wrong, is not told an agent wrote them, and runs on a different model by default (`config.ROLE_DEFAULT_MODELS`). Its objections must quote the listing or profile. Disputed evidence is dropped and the objection is shown in the "Low confidence" flag. Quotes need ≥ 20 characters and must relate to their criterion; a drop quote must state a requirement (a check no prompt mentions). |
| new: no evidence that agents beat simpler set-ups | Baselines with the same deterministic stages | `scripts/eval_agents.py` compares rules-only, one unchecked agent call per item, and the pipeline on the labelled regression corpus, and counts flips (Supervisor changes toward / away from the label). |
| new: provider outage / refusal | Graceful degradation | Per-item fallback to the rule-based score; whole app works in rule-based mode with no key. |

## Why "same inputs → same output" holds

1. Stages 1–3 and the rubric are pure code with explicit tie-breaks (sort by score, then name, then key).
2. Each agent call's cache key is `hash(provider, model, effort, prompt version, system, user, schema)`.
   One scholarship per call means a catalog change elsewhere does not disturb other items' keys.
3. A finished run is stored under a fingerprint of everything that could change the answer. Asking again
   returns that run; the "re-run from scratch" box recomputes and, with a warm cache, reproduces it exactly
   (`test_llm_pipeline_filter_score_verify`).
4. Current Claude models do not accept `temperature`, so sampling control is not available as a lever —
   which is why consistency is built from caching and categorical outputs instead. A cold-cache re-run can
   still differ by a category on borderline items; that is the reason for the Verifier and the
   conservative tie-break.

## Level of agency
**Multi-agent workflow with a deterministic orchestrator** (not autonomous agents). The task decomposes
into fixed stages with typed hand-offs, each needing different context and a different failure policy —
that earns separate agents. Nothing in the task needs an agent to choose its own next step, so the
supervisor is code: an LLM manager would add cost and variance without adding capability. Only the chat
agent has tool autonomy, and its two tools are read-only.

## Changes from the original design
| Original | As built | Reason |
|---|---|---|
| Supervisor is an LLM that "thinks it filtered well" | Code supervisor + independent Verifier agent | "Good enough?" is now checkable: quotes grounded, evidence present, claims verified. Bounded at 2 rounds so it always terminates. |
| LLM scorer outputs scores and probability | LLM outputs categories; code computes numbers | Main source of inconsistency removed; every number has a traceable reason. |
| All scholarships sent to the LLM filter in bulk | One scholarship per call, shortlist of ≤30 | No cross-contamination or context rot; stable cache keys; bounded cost. |
| Criteria extraction with reflexion on every scholarship | Rules for all, LLM lazily for shortlisted, cached | Same quality where it matters, far lower cost. |
| "ARC LLMs" for privacy | Minimise what is sent + pluggable provider | Protects the data regardless of which endpoint is configured. |

## Known limits (be honest in the showcase)
- The estimated chance is a documented heuristic, not a calibrated probability.
- Rule extraction is regex-based and conservative; without an LLM key, fit ratings are keyword overlap and
  never exceed "moderate".
- The Anthropic and OpenAI-compatible provider paths were written against the SDK signatures but have not
  been exercised against a live endpoint in this build (no credentials were available). The agent logic
  itself is covered by tests using a scripted fake model.
- Source coverage is partial — see README "Source status".
- The Scorer and Verifier differ by model but not by model family (both Claude by default; one model on VT ARC).
- The agent-vs-baseline comparison has not been run against a live model yet; only the rules-only numbers exist.
