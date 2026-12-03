// Presenter controls for demo mode, mounted in its own React root beside the app:
// - a bar with the next step of the walkthrough, replay speed, pause / skip and reset;
// - "Behind the scenes": what the supervisor and the four agents are doing, timed to the replay. Students never see
//   this panel in the real app; it shows the audience the pipeline the progress bar summarises.
import { StrictMode, useEffect, useState, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import { attachEssay, autopilot, fillProfile, go, manual, play, playFromStart, resumeAutoplay, stop } from "./autopilot";
import { type AgentCall, nameFor, REC, reviewedOrder } from "./recording";
import { elapsed, exitDemo, finishNow, getState, jobNow, recordedTime, reset, setPaused, subscribe, update } from "./store";
import "./demo.css";

const ROLES = [
  ["extractor", "Extractor", "Reads the listing and pulls out each rule, with a quote"],
  ["filter", "Filter", "Keeps or drops it; a drop must quote the listing"],
  ["scorer", "Scorer", "Rates the fit, citing listing and profile"],
  ["verifier", "Verifier", "Tries to disprove every claim (another model)"],
] as const;

const SPEEDS: [number, string][] = [
  [30, "30 s"],
  [60, "1 min"],
  [120, "2 min"],
  [240, "4 min"],
];

// --- Hooks ------------------------------------------------------------------------------------------------------

const useDemo = () => useSyncExternalStore(subscribe, getState);

/** The autopilot's state: playing or not, and the caption it shows. */
function useAutopilot() {
  useSyncExternalStore(autopilot.subscribe, autopilot.snapshot);
  return { playing: autopilot.playing, caption: autopilot.caption };
}

/** Re-render on a timer: the replay and the URL change without telling us. */
function useTick(ms: number) {
  const [, set] = useState(0);
  useEffect(() => {
    const t = window.setInterval(() => set((n) => n + 1), ms);
    return () => window.clearInterval(t);
  }, [ms]);
}

// --- The walkthrough bar ----------------------------------------------------------------------------------------

function Step() {
  const s = useDemo();
  const auto = useAutopilot();
  const path = window.location.pathname;
  const [busy, setBusy] = useState(false);
  const m = path.match(/^\/p\/([^/]+)\/?([^/]*)/);
  const pid = m ? decodeURIComponent(m[1]!) : "";
  const page = m?.[2] || "matches";
  const stored = pid ? s.profiles[pid] : undefined;
  const running = s.clock && jobNow(s.clock).state === "running";

  let text: React.ReactNode = "Type a profile name (e.g. “maya”) and press Create profile.";
  let action: React.ReactNode = null;
  if (path === "/faq") text = "The FAQ explains every number in plain language.";
  else if (pid && page === "profile" && !stored) {
    text = "Fill in the student, then press Save profile.";
    action = (
      <button
        className="demo-btn primary"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          await manual(() => fillProfile(true));
          setBusy(false);
        }}
      >
        {busy ? "Typing…" : "Fill in sample student"}
      </button>
    );
  } else if (pid && page === "profile" && stored && !stored.essays.length) {
    text = "Add a past essay: the AI pulls out its themes (the text itself never leaves).";
    action = (
      <button className="demo-btn primary" onClick={() => void manual(attachEssay)}>
        Attach sample essay
      </button>
    );
  } else if (pid && page === "profile") {
    text = "Profile and essay saved. Now find scholarships.";
    action = (
      <button className="demo-btn primary" onClick={() => go(`/p/${pid}/matches`)}>
        Go to Matches
      </button>
    );
  } else if (pid && page === "matches" && running) text = "The agents are reviewing the shortlist. Watch them on the right.";
  else if (pid && page === "matches" && s.finished.includes(pid))
    text = "Open “Why this match” on a card, save one, or ask the advisor.";
  else if (pid && page === "matches" && stored && !stored.essays.length) {
    text = "Tip: add the sample essay first so the agents can spot essays to reuse.";
    action = (
      <button className="demo-btn" onClick={() => go(`/p/${pid}/profile`)}>
        Back to Profile
      </button>
    );
  } else if (pid && page === "matches") text = "Press Find my scholarships.";
  else if (pid && page === "advisor") text = "Pick a suggested question. Answers come from the listing and the match analysis.";
  else if (pid && page === "data") text = "Every agent decision is in the audit log.";
  else if (pid && page === "saved") text = "Saved scholarships keep a status and a note.";

  if (auto.playing) {
    text = "Playing by itself…";
    action = null;
  }
  return (
    <div className="demo-step">
      <span>{text}</span>
      {action}
    </div>
  );
}

function Bar() {
  const s = useDemo();
  const auto = useAutopilot();
  useTick(400);
  const job = s.clock ? jobNow(s.clock) : null;
  const running = job?.state === "running";
  const paused = !!s.clock?.pausedAt;
  return (
    <div className="demo-bar" role="region" aria-label="Demo controls">
      <span className="demo-badge" title={`Replaying a real run recorded ${REC.recorded_at} (${REC.health.llm_name})`}>
        Demo
      </span>
      <Step />
      <div className="demo-controls">
        {auto.playing ? (
          <button className="demo-btn" onClick={stop}>
            Stop autoplay
          </button>
        ) : (
          <button
            className="demo-btn primary"
            onClick={() => (window.location.pathname === "/" && !Object.keys(s.profiles).length ? void play() : playFromStart())}
          >
            ▶ Play demo
          </button>
        )}
        {running ? (
          <>
            <button className="demo-btn" onClick={() => setPaused(!paused)}>
              {paused ? "Resume" : "Pause"}
            </button>
            <button className="demo-btn" onClick={finishNow}>
              Skip to end
            </button>
          </>
        ) : (
          <label className="demo-speed">
            Run length
            <select value={s.seconds} onChange={(e) => update({ seconds: Number(e.target.value) })}>
              {SPEEDS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
              <option value={Math.round(REC.run_seconds)}>Real time ({Math.round(REC.run_seconds / 60)} min)</option>
            </select>
          </label>
        )}
        <button className="demo-btn" aria-pressed={s.drawer} onClick={() => update({ drawer: !s.drawer })}>
          Behind the scenes
        </button>
        <button
          className="demo-btn"
          onClick={() => window.confirm("Start the demo over? Profiles, saved items and chats are cleared.") && reset()}
        >
          Reset
        </button>
        {import.meta.env.MODE !== "demo" && (
          <button className="demo-btn" onClick={exitDemo}>
            Exit demo
          </button>
        )}
      </div>
    </div>
  );
}

// --- Behind the scenes ------------------------------------------------------------------------------------------

function summary(c: AgentCall): string {
  const o = c.output as Record<string, unknown>;
  const list = (v: unknown) => (Array.isArray(v) ? (v as string[]) : []);
  switch (c.role) {
    case "extractor": {
      const found = [
        o.min_gpa ? `GPA ≥ ${String(o.min_gpa)}` : "",
        list(o.residency_states).length ? `${list(o.residency_states).join("/")} residents` : "",
        list(o.levels).length ? list(o.levels).join(", ").replace("hs_senior", "HS seniors").replace("undergrad", "undergrads") : "",
        list(o.majors).length ? list(o.majors).slice(0, 2).join(", ") : "",
        o.need_based ? "need-based" : "",
        o.first_generation_required ? "first-gen" : "",
      ].filter(Boolean);
      return found.length ? `Rules found: ${found.join(" · ")}` : "No hard rules beyond the basics";
    }
    case "filter":
      return `${String(o.verdict).replace(/^./, (x) => x.toUpperCase())}: ${String(o.reason ?? "")}`;
    case "scorer": {
      const ev = (o.fit_evidence as { met: boolean }[] | undefined) ?? [];
      const fit = { strong: "Strong", moderate: "Good", weak: "Weak", none: "Low" }[String(o.fit)] ?? String(o.fit);
      const reuse = o.essay_reuse === "full" || o.essay_reuse === "partial" ? " · essay reusable" : "";
      const met = ev.length ? ` · ${ev.filter((e) => e.met).length} of ${ev.length} criteria met` : "";
      return `${fit} fit${met}${reuse}`;
    }
    case "verifier": {
      const checks = (o.checks as { supported: boolean }[] | undefined) ?? [];
      const bad = checks.filter((x) => !x.supported).length;
      return bad
        ? `${bad} of ${checks.length} claims challenged${o.fit_rating_justified ? "" : ` · suggests ${String(o.suggested_fit)} fit`}`
        : `All ${checks.length} claims hold up`;
    }
    default:
      return "";
  }
}

/** An audit event's detail (the API returns it as a JSON string). */
function auditDetail<T>(event: string): T | undefined {
  const d = REC.audit.find((a) => a.event === event)?.detail;
  if (typeof d !== "string") return d as T | undefined;
  try {
    return JSON.parse(d) as T;
  } catch {
    return undefined;
  }
}

const shortName = (n: string) => (n.length > 54 ? `${n.slice(0, 52)}…` : n);

function Drawer() {
  const s = useDemo();
  useTick(250);
  const path = window.location.pathname;
  const pid = path.match(/^\/p\/([^/]+)/)?.[1];
  const clock = s.clock && (!pid || s.clock.pid === decodeURIComponent(pid)) ? s.clock : null;
  const done = pid ? s.finished.includes(decodeURIComponent(pid)) : false;
  const t = clock ? recordedTime(elapsed(clock), clock.seconds) : done ? Infinity : -1;
  const msg = clock ? jobNow(clock).message : done ? "Done." : "";

  const sql = auditDetail<{ kept: number; excluded: Record<string, number> }>("sql_stage");
  const short = auditDetail<{ eligible: number; shortlisted: number; below_cap: number }>("shortlist");
  const excluded = sql ? Object.values(sql.excluded).reduce((a, b) => a + b, 0) : 0;
  const total = REC.health.catalog_total;
  const stage = t < 0 ? -1 : msg.startsWith("Filtering") || msg.startsWith("Starting") || msg.startsWith("Waiting") ? 0
    : msg.startsWith("Shortlisted") ? 1 : msg.startsWith("Agents") ? 2 : msg === "Done." ? 4 : 3;

  const calls = REC.agent_calls.filter((c) => c.key && c.start <= t);
  const working = calls.filter((c) => c.end > t).length;
  const keys = reviewedOrder().filter((k) => calls.some((c) => c.key === k));
  const retried = calls.some((c) => calls.filter((d) => d.key === c.key && d.role === c.role).length > 1);
  const flagged = REC.audit.filter((a) => ["rejected", "downgraded", "unsubstantiated", "llm_failure", "item_error"].includes(a.event));

  const steps: [string, string][] = [
    ["Hard rules (no AI)", sql ? `${total.toLocaleString("en-US")} listings → ${sql.kept.toLocaleString("en-US")} pass the database filter; ${excluded.toLocaleString("en-US")} out for deadline, state, school, GPA or scam signals` : ""],
    ["Shortlist", short ? `${short.eligible} pass every rule check; the top ${short.shortlisted} go to the agents, ${short.below_cap} keep their rule score` : ""],
    ["Agents review", "One scholarship per call, several at once. Every quote is checked against the listing."],
    ["Rubric scores", "Points, chance and effort come from fixed formulas, never from the AI."],
  ];

  return (
    <aside className="demo-drawer" aria-label="Behind the scenes">
      <div className="demo-drawer-head">
        <h2>Behind the scenes</h2>
        <p>What the supervisor and its agents are doing. Students see only the progress bar.</p>
      </div>

      {t < 0 ? (
        <p className="demo-empty">Start a match run to watch the pipeline.</p>
      ) : (
        <>
          <ol className="demo-stages">
            {steps.map(([title, detail], i) => (
              <li key={title} className={i < stage ? "done" : i === stage ? "active" : ""}>
                <b>{title}</b>
                {i <= stage && detail && <span>{detail}</span>}
              </li>
            ))}
          </ol>

          <div className="demo-privacy">
            <b>What the agents see:</b> level, class year, state, majors, activities, interests, awards and essay themes
            (as “Essay 1”). Name, county, city, high school, gender, ethnicity and essay text stay on this computer; GPA
            and colleges are checked by the rules.
          </div>

          {stage >= 2 && (
            <>
              <div className="demo-legend">
                {ROLES.map(([id, name, what]) => (
                  <span key={id} title={what}>
                    <i className={`dot ${id}`} />
                    {name}
                  </span>
                ))}
              </div>
              <ul className="demo-items">
                {keys.map((k) => {
                  const mine = calls.filter((c) => c.key === k);
                  const latest = [...mine].reverse().find((c) => c.end <= t);
                  return (
                    <li key={k}>
                      <div className="demo-item-name">{shortName(nameFor(k))}</div>
                      <div className="demo-pipe">
                        {ROLES.map(([id, name, what]) => {
                          const rc = mine.filter((c) => c.role === id);
                          const active = rc.some((c) => c.end > t);
                          const finished = rc.length > 0 && !active;
                          return (
                            <span
                              key={id}
                              className={`demo-cell ${id} ${active ? "active" : finished ? "done" : ""}`}
                              title={`${name}: ${what}`}
                            >
                              {name}
                              {rc.length > 1 && <small> ×{rc.length}</small>}
                            </span>
                          );
                        })}
                      </div>
                      {latest && <div className="demo-item-note">{summary(latest)}</div>}
                    </li>
                  );
                })}
              </ul>
              <p className="demo-foot">
                {stage >= 4 && "Done. "}
                {calls.length} agent call{calls.length === 1 ? "" : "s"}
                {working > 0 ? ` · ${working} working now` : ""}
                {stage >= 3 && flagged.length > 0 ? ` · supervisor sent ${flagged.length} answer${flagged.length === 1 ? "" : "s"} back or flagged ${flagged.length === 1 ? "it" : "them"}` : ""}
                {retried ? " · ×2 = the supervisor sent an answer back to be redone" : ""}
                {" · "}
                {REC.health.llm_name}
              </p>
            </>
          )}
        </>
      )}
    </aside>
  );
}

/** The autopilot's narration, shown large above the bar like a subtitle. */
function Subtitle() {
  const auto = useAutopilot();
  return (
    <div key={auto.caption} className="demo-subtitle" aria-live="polite" hidden={!auto.caption}>
      {auto.caption}
    </div>
  );
}

function Panel() {
  const s = useDemo();
  useEffect(() => {
    document.body.classList.toggle("demo-drawer-open", s.drawer);
  }, [s.drawer]);
  return (
    <>
      {s.drawer && <Drawer />}
      <Subtitle />
      <Bar />
    </>
  );
}

export function mountPanel() {
  resumeAutoplay();
  const el = document.createElement("div");
  el.id = "demo-root";
  document.body.append(el);
  createRoot(el).render(
    <StrictMode>
      <Panel />
    </StrictMode>,
  );
}
