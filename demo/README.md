# Demo profiles

Three made-up students for presenting ScholarMatch. Every person, essay and detail here is invented.

```
python scripts/load_demo_profiles.py            # load (or reset) demo-aaliyah, demo-marcus, demo-sofia
python scripts/load_demo_profiles.py --remove   # erase them, with their runs, saved items and chats
```

Re-running the loader resets each profile to the state below, which also removes essays uploaded during a demo.
Numbers are from a rule-based run on the 2,500-row catalog of 2026-12-01; they change with each scrape.

| | Aaliyah Brooks | Marcus Hale | Sofia Ramirez |
|---|---|---|---|
| Who | NC high-school senior, Pitt County, going to ECU | VA Virginia Tech junior | SC high-school senior, Lexington County, going to USC |
| Major, GPA | Nursing, 3.4 | Mechanical Engineering, 3.1 | Biology, 3.95 |
| Background | First-generation, Pell, financial need | Navy family (military), financial need | No financial need, "None of these apply to me" |
| Essays | 1 preloaded, 1 left for a live upload | 1 preloaded | none: upload one live |
| Preferences | at most 8 h of effort | at least $1,000, at most 6 h | none |
| Rule-based result | 30 shown (cap), about 1,200 excluded | 30 shown, all VT | 14 shown, incl. Palmetto Fellows, LIFE, HOPE |

## What each one shows

**Aaliyah: the big pool and the deterministic filter.**
- About 1,200 open ECU awards are narrowed to the top 30 by rules before any AI call. On the results page, "why were
  the others left out" shows the reasons: wrong field of study ("For business; your major is Nursing"), graduate-only,
  "for college juniors and seniors", deadlines passed, below the GPA minimum, other schools.
- County-limited awards (Pitt County) pass the locality check; need-based awards pass on her financial need.
- Live essay upload: add `demo/essays/aaliyah_community_service.txt`. Both essays mention her name and county;
  the themes that come back do not (redaction before the one call that sends essay text).
- With AI on, the Scorer can point to an essay she can reuse; matches then show the real essay title, while agents
  only ever saw "Essay 1".

**Marcus: "unknown is not fail" and preferences.**
- Military-family awards (e.g. a veterans scholarship) pass on his military affiliation.
- Group-limited awards ("children of employees of …", club members) are kept with a "Verify — Specific group" flag
  and rank lower, instead of being hidden. Locality and class-year unknowns are flagged the same way.
- A 3.1 GPA passes "3.0 minimum" awards and fails "3.5 minimum" ones.
- Most VT listings give no amount: "$0.00" becomes "Varies" plus a flag, and is kept despite his $1,000 minimum.

**Sofia: state aid and definite exclusions.**
- SC CHE state programs (Palmetto Fellows, LIFE, HOPE) appear next to USC awards; her 3.95 GPA qualifies.
- With no financial need, need-based awards are excluded ("Requires demonstrated financial need").
- "None of these apply to me" makes group-limited awards a definite fail rather than a "Verify".
- Upload `demo/essays/sofia_research_and_medicine.txt` live, then run again: the run fingerprint changes, so a new
  run starts instead of the stored one coming back.

## Tips for the presentation
- An AI-reviewed run takes several minutes on VT ARC (5-15). Run each profile once before presenting; opening the
  profile later returns the stored run instantly (same profile, catalog and date). For a live run on stage, set
  `SM_MAX_LLM_CANDIDATES=5`.
- After an AI run, the **Data & audit** page shows each agent step, the Verifier's challenges and any fallbacks.
- Chat: open a match and ask "Do I qualify if I'm only a sophomore?" or "What do I need to submit?"
