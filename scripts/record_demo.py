"""Record one real match run for the web app's demo mode (`npm run demo`).

Runs the real API in-process against a temporary copy of the catalog, with the provider from `.env`, for a made-up
student: save the profile, upload an essay, start a match run and follow it to the end, then fetch every view the web
app asks for (each sort, the audit log, listings, two advisor answers). Every agent call is logged too (role, which
scholarship, start/end time, the agent's answer), so the demo can show the agents at work. Nothing is written to the
real catalog.

    python scripts/record_demo.py                   # writes frontend/src/demo/recording.json
    python scripts/record_demo.py --cap 8 --db PATH

The student is invented; the recording holds the same data the API would show that student (never essay text).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PID = "maya"
PROFILE = {
    "display_name": "Maya Thompson", "state": "VA", "county": "Montgomery County", "city": "Blacksburg",
    "high_school": "Blacksburg High School", "level": "hs_senior", "class_year": "", "gpa": 3.8,
    "current_school": "", "intended_schools": ["vt"], "majors": ["Computer Science"], "pell_eligible": None,
    "financial_need": True, "us_citizen_or_resident": True, "gender": "female", "ethnicities": [],
    "disability": None, "first_generation": True, "military_affiliation": None, "affiliations": [],
    "no_special_affiliations": True, "age": 17,
    "activities": ["Robotics team captain (3 years)", "Volunteer math tutor at the public library",
                   "Part-time job at a grocery store, 15 hours a week"],
    "interests": ["Artificial intelligence", "Teaching younger students to code"],
    "awards_won": ["Regional FIRST Robotics Engineering Inspiration Award", "AP Scholar with Distinction"],
    "no_essay_only": False, "min_award": 0, "max_effort_hours": None,
}
ESSAY_TITLE = "Why I build robots.txt"
ESSAY = """Nobody in my family has gone to college. My mom works nights at a nursing home and my dad drives a delivery
route, so when I joined the robotics team in ninth grade I was the only one at home who knew what a servo was.
Three years later I am the team captain. I learned to code by breaking things: our first robot drove straight into a
wall during a regional match because I had the sensor readings backwards. I stayed after school for two weeks
rewriting the control loop, and at the next competition we won the Engineering Inspiration Award.
What I liked most was teaching. I started a Saturday coding club at the public library for middle schoolers, many of
them kids like me whose parents work long hours. Watching an eleven-year-old get her first program to run is the best
feeling I know. I work fifteen hours a week at a grocery store to help at home and to save for college, so I plan my
time carefully. I want to study computer science at Virginia Tech, work on AI that helps people, and keep teaching
kids that technology is something they can build, not just use."""
# The advisor page's starter buttons (frontend/src/pages/AdvisorPage.tsx, STARTERS), so the demo can answer them.
QUESTIONS = ["What should I do first?", "Which of my essays could I reuse?", "Why did this get its score?"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=None, help="catalog to copy (default: the configured SM_DB_PATH)")
    ap.add_argument("--cap", type=int, default=8, help="scholarships the agents review (SM_MAX_LLM_CANDIDATES)")
    ap.add_argument("--env", default=str(ROOT / ".env"), help=".env with the AI provider (default: this checkout's)")
    ap.add_argument("--out", default=str(ROOT / "frontend" / "src" / "demo" / "recording.json"))
    args = ap.parse_args()

    os.environ["SM_MAX_LLM_CANDIDATES"] = str(args.cap)
    from dotenv import load_dotenv
    load_dotenv(args.env)
    from scholarmatch import config
    src = Path(args.db) if args.db else config.DB_PATH
    if not src.exists():
        sys.exit(f"No catalog at {src}. Run a scrape or scripts/load_sample.py first.")
    work = Path(tempfile.mkdtemp(prefix="sm-demo-")) / "demo.db"
    shutil.copy(src, work)
    config.DB_PATH = work
    config.MAX_LLM_CANDIDATES = args.cap
    # Empty the copy's agent-response cache, so every agent call is a real one and the replay's timing is real too.
    import sqlite3
    with sqlite3.connect(work) as con:
        con.execute("DELETE FROM llm_cache")
        con.execute("DELETE FROM criteria WHERE kind = 'llm'")  # the Extractor's answers, cached per listing
    print(f"Catalog copy: {work}")

    from fastapi.testclient import TestClient
    from scholarmatch.api.app import create_app
    from scholarmatch.llm import get_llm

    llm = get_llm()
    if not llm.available:
        sys.exit("No AI provider configured: the demo needs a real run. Set one up in .env.")
    calls: list[dict] = []
    lock = threading.Lock()
    t0 = [time.monotonic()]
    inner = llm.structured

    def structured(role, system, user, schema, use_cache=True):
        start = time.monotonic() - t0[0]
        out = inner(role, system, user, schema, use_cache)
        with lock:
            calls.append({"role": role, "start": round(start, 2), "end": round(time.monotonic() - t0[0], 2),
                          "prompt": user, "output": out.model_dump()})
        return out

    llm.structured = structured  # type: ignore[method-assign]
    from scholarmatch.api.jobs import JobRunner
    progress: list[dict] = []
    real_update = JobRunner._update

    def record_update(self, job_id, **fields):
        if "message" in fields:
            progress.append({"t": round(time.monotonic() - t0[0], 2), "message": fields["message"],
                             "fraction": fields.get("fraction", progress[-1]["fraction"] if progress else 0.0)})
            print(f"  {progress[-1]['t']:7.1f}s  {fields['message']}", flush=True)
        real_update(self, job_id, **fields)

    JobRunner._update = record_update  # type: ignore[method-assign]
    client = TestClient(create_app(llm=llm))

    def get(path: str, **params):
        r = client.get(path, params=params)
        r.raise_for_status()
        return r.json()

    rec: dict = {"recorded_at": time.strftime("%Y-%m-%d"), "provider": llm.name,
                 "health": get("/api/health"), "meta": get("/api/meta"), "catalog_stats": get("/api/catalog/stats")}

    r = client.put(f"/api/profiles/{PID}", json=PROFILE)
    r.raise_for_status()
    print("Reading the essay…")
    t0[0] = time.monotonic()
    r = client.post(f"/api/profiles/{PID}/essays", files=[("files", (ESSAY_TITLE, ESSAY.encode(), "text/plain"))])
    r.raise_for_status()
    rec["essay_upload"] = r.json()
    rec["sample_essay"] = {"title": ESSAY_TITLE, "text": ESSAY}  # invented; lets the demo attach the same file
    rec["essay_seconds"] = round(time.monotonic() - t0[0], 1)
    calls.clear()

    print(f"Match run, {args.cap} scholarships to the agents…")
    t0[0] = time.monotonic()
    progress.clear()
    job = client.post(f"/api/profiles/{PID}/runs", json={"force": True}).json()
    while True:
        job = get(f"/api/jobs/{job['job_id']}")
        if job["state"] in ("done", "error"):
            break
        time.sleep(0.25)
    if job["state"] == "error":
        sys.exit(f"The run failed: {job['error']}")
    rec["progress"] = progress
    rec["run_seconds"] = round(time.monotonic() - t0[0], 1)

    runs = {}
    for sort in rec["meta"]["sorts"]:
        for hide in (False, True):
            runs[f"{sort}|{hide}"] = get(f"/api/profiles/{PID}/runs/latest", sort=sort, limit=5000, hide_unverified=hide)
    rec["runs"] = runs
    view = runs[f"{rec['meta']['sorts'][0]}|False"]
    rec["audit"] = get(f"/api/runs/{view['run_id']}/audit")

    # Which scholarship each agent call was about: the reviewed item (kept, or dropped by an agent) whose name appears
    # in the prompt.
    reviewed = [x for x in view["results"] if not x["below_cap"]] + [
        {"scholarship_key": e["scholarship_key"], "name": e["name"]} for e in view["exclusions"]]
    for c in calls:
        prompt = c.pop("prompt")
        hit = next((x for x in sorted(reviewed, key=lambda x: -len(x["name"])) if x["name"] in prompt), None)
        c["key"] = hit["scholarship_key"] if hit else None
    rec["agent_calls"] = sorted(calls, key=lambda c: c["start"])
    rec["names"] = {x["scholarship_key"]: x["name"] for x in reviewed}

    rec["scholarships"] = {x["scholarship_key"]: get(f"/api/scholarships/{x['scholarship_key']}")
                           for x in view["results"][:40]}
    rec["profile"] = get(f"/api/profiles/{PID}")

    top = reviewed[0]["scholarship_key"] if reviewed else None
    rec["chat"] = {}
    if top:
        print("Asking the advisor…")
        for q in QUESTIONS:
            client.post(f"/api/profiles/{PID}/chat/{top}", json={"question": q}).raise_for_status()
        rec["chat"][top] = get(f"/api/profiles/{PID}/chat/{top}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB): {len(rec['agent_calls'])} agent calls, "
          f"run took {rec['run_seconds']} s.")


if __name__ == "__main__":
    main()
