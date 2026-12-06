# ScholarMatch

Matches high-school seniors and college students in VA / NC / SC to scholarships they can realistically
win, and explains every recommendation. Deterministic rules decide eligibility; a supervised multi-agent
pipeline (Extractor → Filter → Scorer → Verifier) judges fit; code computes every number.

Design docs: [docs/requirements.md](docs/requirements.md) · [docs/architecture.md](docs/architecture.md)

## Requirements

- **Python 3.12+** on Windows, macOS or Linux.
- **Node.js 20.19+ or 22.12+** (with npm), only for the React web app. The Streamlit app needs Python only.
- Optional: an Anthropic API key or an OpenAI-compatible endpoint to turn the AI agents on. Without one, the app runs
  in **rule-based mode**.

Step-by-step install for each operating system, and fixes for common problems: **[docs/setup.md](docs/setup.md)**.
New to this on Windows? Follow **[Windows: step by step](docs/setup.md#windows-step-by-step-for-a-new-user)**:
every command from a fresh PC to the running app.

## Quick start

Run every command from the project folder (the one that holds this README). From a zip, extract it first and open a
terminal in the extracted folder. The zip has no `.env` and no `data/`: the app runs rule-based without a key, and
`load_sample.py` below creates the catalog.

Create a virtual environment and install the packages.

Windows (PowerShell):

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

macOS / Linux:

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
```

Then, on any system (with the venv active, `python` is the venv's Python):

```bash
python scripts/load_sample.py
```

```bash
python -m scholarmatch.serve
```

`load_sample.py` loads a small real snapshot (77 rows) with no network access so you can try the app
immediately. `scholarmatch.serve` builds the React web app the first time (needs Node.js), starts it and opens
http://127.0.0.1:8000. For the Streamlit app instead, which needs no Node.js:

```bash
python -m streamlit run app.py --server.port 8517
```

With no LLM key the app runs in **rule-based mode**; copy `.env.example` to `.env` and add a key to turn the agents on.

## HTTP API (for a custom front end)

The same operations as the Streamlit app are available as JSON endpoints (FastAPI), for a React / TypeScript or
other front end:

```bash
python -m scholarmatch.api
```

It serves `http://127.0.0.1:8000`; interactive docs are at `/docs` and the OpenAPI schema at `/openapi.json`
(generate TypeScript types from it, e.g. with `openapi-typescript`). Match runs can take minutes with the agents on,
so `POST /api/profiles/{id}/runs` starts a background job: follow it with `GET /api/jobs/{job_id}` or the
server-sent events at `GET /api/jobs/{job_id}/events`, then read `GET /api/profiles/{id}/runs/latest`.

The API returns the student's own profile (name, location) and has no login, so it listens on 127.0.0.1 only. Keep it
that way unless you add authentication. `SM_API_HOST`, `SM_API_PORT` and `SM_API_CORS_ORIGINS` (default: the Vite dev
server on port 5173) change the defaults.

### Web app (React + TypeScript)

`frontend/` is a custom web app on top of the API. To run everything with one command (needs Node.js the first
time, to build the app):

```bash
python -m scholarmatch.serve
```

It installs the npm packages and builds the app when they are missing or out of date, starts the API, which also
serves the app, and opens http://127.0.0.1:8000. Options: `--no-build`, `--no-browser`, `--port N`.

For live reload while editing the front end, run the API and the Vite dev server separately instead:

```bash
python -m scholarmatch.api
```

```bash
cd frontend
npm install
npm run dev
```

Then open http://localhost:5173. See [frontend/README.md](frontend/README.md).

## Configuration (`.env`, copy from `.env.example`; every setting is listed there)

| Setting | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Enables the agents with Claude (default model `claude-opus-5-5` for every role). |
| `SM_MODEL_EXTRACTOR` / `_FILTER` / `_SCORER` / `_VERIFIER` / `_CHAT` | Per-role model override, e.g. a cheaper model for extraction and screening. |
| `SM_LLM_PROVIDER=openai_compat` + `SM_OPENAI_BASE_URL`, `SM_OPENAI_API_KEY`, `SM_OPENAI_MODEL` | Use any OpenAI-compatible endpoint instead (e.g. a university-hosted gateway). |
| `SCRAPER_CONTACT_EMAIL` | Required before scraping; goes in the User-Agent. |
| `SM_MAX_LLM_CANDIDATES` (30), `SM_MAX_RESULTS` (15) | How many matches the AI agents review per run (the rest stay listed, rule-scored), and the API's default list length. |

Rough cost per match run with agents on: up to 30 scholarships × about 4 calls each on the first run;
repeat runs are served from the cache.

## Building the catalog

```bash
python -m scholarmatch.scrapers.runner --sources vt,ecu,sc_che,gsites,manual
```

```bash
python -m scholarmatch.scrapers.runner --sources usc --max-pages 20
```

The runner re-checks robots.txt, waits 2 s between requests per host, caches every page under
`data/http_cache/`, and prints a summary. USC has hundreds of listing pages: run it in pieces, off-peak;
re-runs reuse the cache. Output: `data/scholarmatch.db`, `data/export/<source>.jsonl`, `data/export/combined.csv`.

### Source status

| Source (brief part) | Status |
|---|---|
| AcademicWorks — VT, USC, ECU (1) | **Implemented.** Selectors verified on VT; same platform for the others. |
| SC Commission on Higher Education (4D) | **Implemented.** PDFs are linked in `extra.documents`, not downloaded. |
| Google Sites counselor lists (2B) | **Implemented, heuristic.** The Queen City 2 College page is a 2022 list: rows are kept but marked ended. Embedded Google Docs are not fetched yet. |
| Hand-entered CSVs (`manual_sources/`) | **Implemented.** See `manual_sources/README.md`. |
| SCHEV (4A) | **Manual.** Site returns 403 to automated clients; brief says stop and copy the tables by hand. |
| NCSEAA (4B), SC Tuition Grants (4E) | **Manual.** NCSEAA blocks AI crawlers and the brief suggests transcribing; SC Tuition Grants is one record. |
| College Board BigFuture (2A) | **Not built.** The brief requires confirming College Board's terms first; they could not be retrieved here. |
| CareerOneStop API (3) | **Not built.** Needs your `COS_USER_ID` / `COS_API_TOKEN` and the current API docs (unreachable from the build environment); the brief forbids guessing endpoints. The geo_scope rule is implemented and tested. |
| CFNC (4C) | **Excluded** — terms prohibit automated collection. |

Also note the brief's caveat: a permissive robots.txt is not a data licence. Check Blackbaud's AcademicWorks
terms before any public or commercial use.

## Tests

```bash
python -m pytest -q
```

Tests use a temporary database, real page fixtures for the parsers, synthetic scholarships for the
pipeline, and a scripted fake model for the agents (no network, no key).

## Layout

```
app.py                     Streamlit UI
frontend/                  React + TypeScript web app (talks to the HTTP API)
scholarmatch/
  config.py  models.py  db.py  textutil.py
  llm/                     provider interface + response cache; anthropic, openai_compat, offline
  scrapers/                http (politeness), academicworks, state_aid, gsites, manual, pending, runner
  ingest/                  scam screen, rule-based criteria extraction
  matching/                hard_filter (SQL + rule checks), rubric (all scoring math)
  agents/                  workers (prompts + calls), supervisor (orchestration), chat
  api/                     FastAPI app (routes, request/response schemas, background run jobs)
  profile_io.py            essay upload reading + list parsing (shared by Streamlit and the API)
  run_summary.py           run labels and display helpers (shared by Streamlit and the API)
scripts/load_sample.py     offline sample catalog
manual_sources/            hand-entered CSVs
tests/                     pytest suite + fixtures
docs/                      requirements and architecture as built
```

## Limits to know about
- "Est. chance" is a transparent heuristic (pool size, number of awards, fit), not a statistic.
- The live LLM paths have not been run against a real endpoint yet; do one end-to-end run with your key and
  read the Supervisor log on the **Data & audit** page before relying on it.
- Profiles are local handles with no login. Do not host this publicly as-is.
