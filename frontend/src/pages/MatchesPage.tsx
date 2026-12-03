import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api, ApiError, type Job, type MatchResult, type RunView, unwrap } from "../api/client";
import { type FaqId, InfoLink, type Restore, useRestore } from "../components/InfoLink";
import { ResultCard } from "../components/ResultCard";
import { useApp } from "../Layout";
import { daysUntil, dueIn, errorText, shortDate, useLoad } from "../lib";

const jobKey = (pid: string) => `scholarmatch.job.${pid}`;

function remember(pid: string, jobId: string | null) {
  try {
    if (jobId) sessionStorage.setItem(jobKey(pid), jobId); // reconnect after a page reload
    else sessionStorage.removeItem(jobKey(pid));
  } catch {
    /* storage blocked: reconnecting is a convenience only */
  }
}

/** Follow a background run over server-sent events until it is done or fails. */
function useRunJob(pid: string, onDone: () => void) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const source = useRef<EventSource | null>(null);
  // Read through a ref: `onDone` changes with the sort order, and that must neither restart the stream nor make the
  // finished run reload with a sort the student has since changed.
  const doneRef = useRef(onDone);
  doneRef.current = onDone;
  const retries = useRef(0);

  // Don't spin forever when the run can't be followed (e.g. the API restarted and forgot the job).
  const lost = useCallback(() => {
    source.current?.close();
    remember(pid, null);
    setJob(null);
    setError("Lost touch with the run. Press Find again; a finished run is reused, so nothing is lost.");
  }, [pid]);

  const follow = useCallback(
    (j: Job) => {
      source.current?.close();
      setJob(j);
      if (j.state === "done" || j.state === "error") {
        remember(pid, null);
        doneRef.current();
        return;
      }
      remember(pid, j.job_id);
      const es = new EventSource(`/api/jobs/${j.job_id}/events`);
      source.current = es;
      const update = (e: MessageEvent<string>) => setJob(JSON.parse(e.data) as Job);
      const finish = (e: MessageEvent<string>) => {
        update(e);
        es.close();
        remember(pid, null);
        doneRef.current();
      };
      es.addEventListener("progress", update);
      es.addEventListener("done", finish);
      es.addEventListener("error", (e) => {
        if (e instanceof MessageEvent && e.data) return finish(e); // the run failed: the server sent the Job
        if (es.readyState !== EventSource.CLOSED) return; // a dropped connection that EventSource retries by itself
        // The browser gave up on the stream. That also happens when the page unloads, so ask the API before
        // forgetting the job (forgetting it on unload broke picking the run up again after a reload).
        api
          .GET("/api/jobs/{job_id}", { params: { path: { job_id: j.job_id } } })
          .then(({ data }) => {
            if (data && ++retries.current <= 3) return follow(data); // still known: reconnect, or finish if done
            lost(); // forgotten (404), API down behind the dev proxy (5xx), or keeps dropping
          })
          .catch(() => lost()); // the API itself is down
      });
    },
    [pid, lost],
  );

  // Pick up a run that was still going when the page was reloaded.
  useEffect(() => {
    let stored: string | null = null;
    try {
      stored = sessionStorage.getItem(jobKey(pid));
    } catch {
      /* ignore */
    }
    if (stored)
      api
        .GET("/api/jobs/{job_id}", { params: { path: { job_id: stored } } })
        .then(({ data }) => (data ? follow(data) : remember(pid, null)))
        .catch(() => undefined); // API unreachable: the layout already says so
    return () => source.current?.close();
  }, [pid, follow]);

  async function start(force: boolean) {
    setError("");
    retries.current = 0;
    try {
      follow(await unwrap(api.POST("/api/profiles/{pid}/runs", { params: { path: { pid } }, body: { force } })));
    } catch (e) {
      setError(errorText(e));
    }
  }

  const running = job?.state === "queued" || job?.state === "running";

  // Watchdog. A proxy (Vite's dev proxy does this) can keep the browser's stream open after the API behind it has
  // gone, so the stream alone can't be trusted to report a lost run. Check the job itself now and then.
  const jobId = running ? job.job_id : null;
  useEffect(() => {
    if (!jobId) return;
    const timer = window.setInterval(() => {
      api
        .GET("/api/jobs/{job_id}", { params: { path: { job_id: jobId } } })
        .then(({ data }) => {
          if (!data) lost();
          else if (data.state === "done" || data.state === "error") follow(data); // a finish the stream missed
        })
        .catch(() => lost());
    }, 15000);
    return () => window.clearInterval(timer);
  }, [jobId, follow, lost]);

  return { job, running, error, start };
}

type Filter = "all" | "strong" | "soon" | "quick";
const ALL_RESULTS = 5000; // the cards are filtered here, so load the whole run
const PAGE = 24; // cards drawn at a time; "Show more" adds the next page

const FILTERS: [Filter, string][] = [
  ["all", "All"],
  ["strong", "Strong fit"],
  ["soon", "Due in 30 days"],
  ["quick", "2 hours or less"],
];

export function MatchesPage() {
  const { pid = "" } = useParams();
  const { meta, profiles, announce } = useApp();
  // Back from the FAQ: start with the filters, sort and page length the student left with.
  const location = useLocation();
  const [back] = useState(() => (location.state as { restore?: Restore } | null)?.restore?.view);
  const [sort, setSort] = useState(String(back?.sort ?? meta.sorts[0] ?? "Best overall match"));
  const [hideUnverified, setHideUnverified] = useState(back?.hideUnverified === true);
  const [filter, setFilter] = useState<Filter>((back?.filter as Filter | undefined) ?? "all");
  const [force, setForce] = useState(false);
  const [limit, setLimit] = useState(Number(back?.limit ?? PAGE));
  const firstView = useRef(true);
  useEffect(() => {
    if (firstView.current) firstView.current = false; // keep a restored page length
    else setLimit(PAGE);
  }, [filter, sort, hideUnverified]);
  const known = profiles.includes(pid);
  // Set once the student changes the view; from then on the result count below is a live region that is read out.
  const [viewChanged, setViewChanged] = useState(false);

  const run = useLoad(async (): Promise<RunView | null> => {
    try {
      return await unwrap(
        api.GET("/api/profiles/{pid}/runs/latest", {
          params: { path: { pid }, query: { sort, limit: ALL_RESULTS, hide_unverified: hideUnverified } },
        }),
      );
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  }, [pid, sort, hideUnverified]);
  const profile = useLoad(
    async () => (known ? await unwrap(api.GET("/api/profiles/{pid}", { params: { path: { pid } } })) : null),
    [pid, known],
  );
  const saved = useLoad(() => unwrap(api.GET("/api/profiles/{pid}/saved", { params: { path: { pid } } })), [pid]);
  const savedKeys = new Set((saved.data ?? []).map((s) => s.key));
  const reloadRun = run.reload;
  const { job, running, error, start } = useRunJob(pid, reloadRun);
  const restore = useRestore(run.data !== undefined && profile.data !== undefined);
  const view = { filter, sort, hideUnverified, limit };
  const info = (faq: FaqId, about: string) => <InfoLink faq={faq} about={about} view={view} />;

  if (!known)
    return (
      <section className="hero">
        <div className="hero-title">
          <h1>Your matches</h1>
        </div>
        <p className="muted">
          Create and save a <Link to={`/p/${pid}/profile`}>profile</Link> first.
        </p>
      </section>
    );

  async function toggleSave(key: string, name: string) {
    const params = { params: { path: { pid, key } } };
    try {
      if (savedKeys.has(key)) {
        await unwrap(api.DELETE("/api/profiles/{pid}/saved/{key}", params));
        announce(`Removed ${name} from saved`);
      } else {
        await unwrap(api.PUT("/api/profiles/{pid}/saved/{key}", { ...params, body: { status: "interested", note: "" } }));
        announce(`Saved ${name}`);
      }
      await saved.reload();
    } catch (e) {
      window.alert(errorText(e));
    }
  }

  const v = run.data;
  const results = v?.results ?? [];
  const asOf = v?.as_of ?? new Date().toISOString().slice(0, 10);
  const days = (r: MatchResult) => daysUntil(r.deadline, asOf);
  const tests: Record<Filter, (r: MatchResult) => boolean> = {
    all: () => true,
    strong: (r) => r.judgement?.fit === "strong",
    soon: (r) => (days(r) ?? Infinity) <= 30,
    quick: (r) => r.effort_hours <= 2,
  };
  const count = (f: Filter) => results.filter(tests[f]).length;
  const shown = results.filter(tests[filter]);
  // The API lists items the agents reviewed before items ranked below the AI-review cap (`below_cap`), in every sort.
  const visible = shown.slice(0, limit);
  const reviewedCards = visible.filter((r) => !r.below_cap);
  const ruleCards = visible.filter((r) => r.below_cap);
  const belowCap = results.filter((r) => r.below_cap).length;
  const reviewedCount = Number(v?.stats.reviewed ?? 0);
  const card = (r: MatchResult) => (
    <ResultCard
      key={r.scholarship_key}
      r={r}
      pid={pid}
      asOf={asOf}
      reviewCap={reviewedCount}
      saved={savedKeys.has(r.scholarship_key)}
      onToggleSave={() => toggleSave(r.scholarship_key, r.name)}
      view={view}
      startOpen={restore?.card === r.scholarship_key}
    />
  );
  const reuse = results.filter((r) => r.judgement?.essay_reuse === "full" || r.judgement?.essay_reuse === "partial").length;
  const upcoming = results
    .filter((r) => r.deadline)
    .sort((a, b) => a.deadline!.localeCompare(b.deadline!))
    .slice(0, 4);
  const firstName = profile.data?.profile.display_name?.split(/\s+/)[0];
  const excluded = v ? Object.values(v.exclusion_counts).reduce((a, b) => a + b, 0) : 0;

  return (
    <section>
      <div className="hero">
        <div className="hero-top">
          <div className="hero-title">
            <h1>
              {v
                ? firstName
                  ? `${firstName}, you qualify for ${v.total_results} scholarship${v.total_results === 1 ? "" : "s"}`
                  : `${v.total_results} scholarship${v.total_results === 1 ? "" : "s"} you qualify for`
                : "Find scholarships you can win"}
            </h1>
          </div>
          {v && v.total_results > 0 && (
            <div className="hero-stats">
              <div className="hero-stat"><b>{count("strong")}</b><span>strong fits</span></div>
              <div className="hero-stat"><b>{count("soon")}</b><span>due in 30 days</span></div>
              <div className="hero-stat"><b>{reuse}</b><span>reuse an essay</span></div>
            </div>
          )}
        </div>
        <div className="hero-actions">
          <button className="primary" disabled={running} onClick={() => start(force)}>
            {v ? "Refresh matches" : "Find my scholarships"}
          </button>
          <label className="check small">
            <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} />
            Re-run from scratch
          </label>
          {info("same-results", "re-running a match")}
          {v && (
            <span className="hero-meta">
              {v.review_mode}
              {belowCap > 0 && ` · ${belowCap} more by rules only`} · {shortDate(v.as_of)}
              {v.stale && <span className="stale"> · profile or catalog changed, refresh</span>}{" "}
              {info("modes", "AI review and rule-based mode")}
            </span>
          )}
        </div>
        {running && job && (
          <div className="progress" role="status">
            <div className="bar" style={{ width: `${Math.round(job.fraction * 100)}%` }} />
            <span>{job.message}</span>
          </div>
        )}
      </div>

      {job?.state === "error" && <div className="notice error" role="alert">The run failed: {job.error}</div>}
      {error && <div className="notice error" role="alert">{error}</div>}
      {run.error && <div className="notice error" role="alert">{run.error}</div>}

      {v === null && !running && (
        <div className="notice info">Rules check every listing first; only real candidates go to the AI reviewers.</div>
      )}

      {v && (
        <div className="matches-layout">
          <div className="matches-main">
            {v.total_results === 0 ? (
              <div className="notice warn">
                <p>
                  <strong>No matches right now.</strong> Nothing was hidden silently; the reasons are below.{" "}
                  {info("missing", "why scholarships are left out")}
                </p>
                <p>
                  Try: add colleges you're applying to · fill in GPA, county and major · turn off no-essay only · lower
                  the minimum award.
                </p>
              </div>
            ) : (
              <>
                <div className="toolbar">
                  {FILTERS.map(([f, label]) => (
                    <button
                      key={f}
                      className={`chip-btn ${count(f) === 0 ? "zero" : ""}`}
                      aria-pressed={filter === f}
                      onClick={() => {
                        setViewChanged(true);
                        setFilter(f);
                      }}
                    >
                      {label} <span className="count">{count(f)}</span>
                    </button>
                  ))}
                  <button
                    className="chip-btn"
                    aria-pressed={hideUnverified}
                    onClick={() => {
                      setViewChanged(true);
                      setHideUnverified(!hideUnverified);
                    }}
                  >
                    Hide “verify”
                  </button>
                  <label className="sort">
                    Sort
                    <select
                      value={sort}
                      onChange={(e) => {
                        setViewChanged(true);
                        setSort(e.target.value);
                      }}
                    >
                      {meta.sorts.map((s) => (
                        <option key={s}>{s}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <p className="sr-only" role="status">
                  {viewChanged && !run.loading
                    ? `${shown.length} scholarship${shown.length === 1 ? "" : "s"} shown${sort ? `, sorted by ${sort.toLowerCase()}` : ""}`
                    : ""}
                </p>
                {shown.length === 0 ? (
                  <div className="empty" style={{ marginTop: "1.1rem" }}>
                    <p>No matches in this view.</p>
                    <button
                      onClick={() => {
                        setFilter("all");
                        setHideUnverified(false);
                      }}
                    >
                      Clear filters
                    </button>
                  </div>
                ) : (
                  <>
                    {reviewedCards.length > 0 && <div className="cards">{reviewedCards.map(card)}</div>}
                    {ruleCards.length > 0 && (
                      <section aria-labelledby="rules-only-head" className="rules-only">
                        <div className="rules-only-head">
                          <h2 id="rules-only-head">Checked by rules only {info("rules-only", "rules-only matches")}</h2>
                          <p className="muted small">
                            These pass every rule check but ranked below the top {reviewedCount} that the AI reviewers
                            read, so their fit and chance come from the rules alone. Open the listing to judge the fit
                            yourself.
                          </p>
                        </div>
                        <div className="cards">{ruleCards.map(card)}</div>
                      </section>
                    )}
                    {shown.length > visible.length && (
                      <div className="show-more">
                        <button onClick={() => setLimit((n) => n + PAGE)}>
                          Show {Math.min(PAGE, shown.length - visible.length)} more
                        </button>
                        <span className="muted small">
                          {visible.length} of {shown.length} shown
                        </span>
                      </div>
                    )}
                  </>
                )}
              </>
            )}

            <details className="panel" style={{ marginTop: "1.5rem" }}>
              <summary>Why not the others? ({excluded} excluded)</summary>
              <p className="muted small">
                Every scholarship the rules left out, by reason. Nothing is hidden silently.{" "}
                {info("missing", "why scholarships are left out")}
              </p>
              <table>
                <tbody>
                  {Object.entries(v.exclusion_counts).map(([reason, n]) => (
                    <tr key={reason}>
                      <td>{reason}</td>
                      <td className="num">{n}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {v.exclusions.length > 0 && (
                <>
                  <h2 className="kicker">Removed individually</h2>
                  <div className="scroll">
                    <table>
                      <thead>
                        <tr><th>Scholarship</th><th>Stage</th><th>Reason</th></tr>
                      </thead>
                      <tbody>
                        {v.exclusions.map((e) => (
                          <tr key={e.scholarship_key}>
                            <td>{e.name}</td>
                            <td className="nowrap">{e.stage.replaceAll("_", " ")}</td>
                            <td>{e.reason}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </details>
          </div>

          <aside className="matches-side">
            {upcoming.length > 0 && (
              <section className="panel" aria-label="Due soon">
                <h2 style={{ margin: 0 }}>Due soon</h2>
                <ol className="plain due-list">
                  {upcoming.map((r) => {
                    const d = new Date(`${r.deadline!.slice(0, 10)}T00:00:00`);
                    const n = days(r);
                    return (
                      <li key={r.scholarship_key}>
                        <span className={`due-date ${n !== null && n <= 14 ? "urgent" : ""}`} aria-hidden="true">
                          <small>{d.toLocaleDateString("en-US", { month: "short" }).toUpperCase()}</small>
                          <b>{d.getDate()}</b>
                        </span>
                        <span>
                          <span className="due-name">{r.name}</span>
                          <span className="sr-only">, due {shortDate(r.deadline)}</span>
                          {n !== null && (
                            <span className={`due-in ${n <= 14 ? "urgent" : ""}`}>Due {dueIn(n)}</span>
                          )}
                        </span>
                      </li>
                    );
                  })}
                </ol>
              </section>
            )}
            <section className="panel stack" aria-label="Advisor">
              <h2 style={{ margin: 0 }}>Ask the advisor</h2>
              <p className="muted small" style={{ margin: 0 }}>
                Questions about any match, answered from the listing.
              </p>
              <Link className="button primary" to={`/p/${pid}/advisor`}>
                Open advisor
              </Link>
            </section>
          </aside>
        </div>
      )}
    </section>
  );
}
