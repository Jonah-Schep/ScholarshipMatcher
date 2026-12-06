# ScholarMatch web app (React + TypeScript)

A custom front end for the ScholarMatch HTTP API (`scholarmatch/api`). It does everything the Streamlit app does:
profile and essays, match runs with live progress, saved scholarships, the advisor chat, and the data & audit page.

## Run it

Needs Node.js 20.19+ or 22.12+ (Vite 8's minimum) and the Python setup from [docs/setup.md](../docs/setup.md).

Start the API from the project root, then the dev server from this folder:

```bash
python -m scholarmatch.api
```

```bash
npm install
npm run dev
```

Open http://localhost:5173. The dev server proxies `/api` to the API on `127.0.0.1:8000`, so there is no CORS setup and
no API address in the code. If you change `SM_API_PORT`, change the target in `vite.config.ts` too.

## Demo mode (for presentations)

In the running app, open `/demo` (there is a link on the start page), for example http://127.0.0.1:8000/demo with
`python -m scholarmatch.serve`. That browser tab switches to the demo until you press "Exit demo"; other tabs and your
own profiles are untouched. Open `/demo/play` (or press "▶ Play demo" in the bar) and it plays by itself, with a
cursor and captions: the student creates a profile, types it in, adds an essay, runs the match (agents in the drawer),
opens "Why this match" and asks the advisor a question. About 2½ minutes with the 1-minute run. To run it with no API at all:

```bash
npm run demo
```

and open http://localhost:5174. No API or AI provider is needed: the app's `/api` calls are answered in the browser from a
real run recorded earlier (`src/demo/recording.json`), so the whole flow (create a profile, add an essay, find
scholarships, open a match, ask the advisor) works offline and the match run takes as long as you pick (30 s to the
real length). A bar at the bottom says what to do next and has buttons that fill in the sample student and attach the
sample essay; "Behind the scenes" shows the rule stages and the four agents working on each scholarship, timed to the
recorded run. Pause, skip and reset are in the bar. `npm run build:demo` builds it to `dist-demo/` and
`npm run preview:demo` serves that build. In the normal build the demo is a separate chunk that is only downloaded when someone opens `/demo`.

Record a new run (it uses the AI provider in `.env`, works on a copy of the catalog, and takes several minutes):

```bash
python scripts/record_demo.py --cap 8
```

## Scripts

| Command | What it does |
|---|---|
| `npm run dev` | Dev server with hot reload (port 5173) |
| `npm run typecheck` | Type-check only |
| `npm run build` | Type-check, then build to `dist/` |
| `npm run demo` | Demo mode: a recorded run replayed in the browser, no API (port 5174) |
| `npm run build:demo` | Build demo mode to `dist-demo/` |
| `npm run gen:api` | Regenerate `src/api/schema.d.ts` from `openapi.json` |

## When the API changes

The TypeScript types come from the API's OpenAPI schema, so a changed route or field shows up as a type error:

```bash
python scripts/export_openapi.py
```

```bash
npm run gen:api
npm run typecheck
```

## Layout

```
src/api/client.ts      typed client (openapi-fetch) + ApiError / unwrap
src/api/schema.d.ts    generated, do not edit
src/Layout.tsx         sidebar, profile picker, loads meta + health once
src/pages/             one file per page (routes in main.tsx: /p/<profile>/<page>)
src/components/        ResultCard
src/lib.ts             useLoad hook, money / amount formatting, list parsing
```

TypeScript is pinned to 5.x: `openapi-typescript` needs TypeScript's JavaScript compiler API, which TypeScript 7 no
longer ships.
