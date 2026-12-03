// Presenter controls for demo mode, mounted in its own React root beside the app:
// - a bar with the next step of the walkthrough, replay speed, pause / skip and reset;
// - "Behind the scenes": what the supervisor and the four agents are doing, timed to the replay. Students never see
//   this panel in the real app; it shows the audience the pipeline the progress bar summarises.
import { StrictMode, useEffect, useState, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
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

// --- Driving the app's own form like a person would (so the audience sees it fill in) --------------------------

const sleep = (ms: number) => new Promise((r) => window.setTimeout(r, ms));

function control(label: string): HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement | null {
  for (const f of document.querySelectorAll<HTMLElement>("form .field")) {
    const text = f.querySelector(":scope > span, :scope > label")?.textContent ?? "";
    if (text.startsWith(label)) return f.querySelector("input, select, textarea");
  }
  return null;
}

function setValue(el: HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement, value: string) {
  const proto = Object.getPrototypeOf(el) as object;
  Object.getOwnPropertyDescriptor(proto, "value")?.set?.call(el, value);
  el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? "change" : "input", { bubbles: true }));
}

async function type(label: string, text: string) {
  const el = control(label);
  if (!el) return;
  el.scrollIntoView({ block: "center", behavior: "smooth" });
  el.focus();
  if (el instanceof HTMLSelectElement || (el instanceof HTMLInputElement && el.type === "number")) {
    setValue(el, text);
    await sleep(180);
    return;
  }
  for (let i = 1; i <= text.length; i++) {
    setValue(el, text.slice(0, i));
    await sleep(text.length > 60 ? 6 : 22);
  }
  await sleep(120);
}

const tri = (v: boolean | null | undefined) => (v == null ? "" : v ? "yes" : "no");

async function fillProfile() {
  const p = REC.profile.profile;
  await type("Name", p.display_name ?? "");
  await type("I am a", p.level ?? "hs_senior");
  await type("State of residence", p.state ?? "VA");
  await type("County", p.county ?? "");
  await type("City", p.city ?? "");
  await type("High school", p.high_school ?? "");
  await type("Unweighted GPA", String(p.gpa ?? ""));
  for (const k of p.intended_schools ?? []) {
    const name = REC.meta.schools[k];
    const box = [...document.querySelectorAll<HTMLLabelElement>("form fieldset label.check")].find(
      (l) => l.textContent?.trim() === name,
    )?.querySelector("input");
    if (box && !box.checked) box.click();
    await sleep(150);
  }
  await type("Major(s)", (p.majors ?? []).join(", "));
  await type("Financial need", tri(p.financial_need));
  await type("Clubs, sports", (p.activities ?? []).join("\n"));
  await type("Interests and career", (p.interests ?? []).join("\n"));
  await type("Scholarships / honors", (p.awards_won ?? []).join("\n"));
  const more = document.querySelector<HTMLDetailsElement>("form details");
  if (more) more.open = true;
  await type("Gender", p.gender ?? "");
  await type("First-generation", tri(p.first_generation));
  await type("Age", String(p.age ?? ""));
  const none = [...document.querySelectorAll<HTMLLabelElement>("form label.check")].find((l) =>
    l.textContent?.startsWith("None of these apply"),
  )?.querySelector("input");
  if (none && none.checked !== !!p.no_special_affiliations) none.click();
  document.querySelector<HTMLButtonElement>("form button[type=submit]")?.scrollIntoView({ block: "center", behavior: "smooth" });
  document.querySelector<HTMLButtonElement>("form button[type=submit]")?.focus();
}

function attachEssay() {
  const input = document.querySelector<HTMLInputElement>('input[type=file][aria-label="Add essays"]');
  if (!input) return;
  const dt = new DataTransfer();
  dt.items.add(new File([REC.sample_essay.text], REC.sample_essay.title, { type: "text/plain" }));
  input.files = dt.files;
  input.dispatchEvent(new Event("change", { bubbles: true }));
}

/** Navigate the app's router from outside it. */
function go(path: string) {
  window.history.pushState(null, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

// --- Hooks ------------------------------------------------------------------------------------------------------

const useDemo = () => useSyncExternalStore(subscribe, getState);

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
          await fillProfile();
          setBusy(false);
        }}
      >
        {busy ? "Typing…" : "Fill in sample student"}
      </button>
    );
  } else if (pid && page === "profile" && stored && !stored.essays.length) {
    text = "Add a past essay: the AI pulls out its themes (the text itself never leaves).";
    action = (
      <button className="demo-btn primary" onClick={attachEssay}>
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

  return (
    <div className="demo-step">
      <span>{text}</span>
      {action}
    </div>
  );
}

function Bar() {
  const s = useDemo();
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

function Panel() {
  const s = useDemo();
  useEffect(() => {
    document.body.classList.toggle("demo-drawer-open", s.drawer);
  }, [s.drawer]);
  return (
    <>
      {s.drawer && <Drawer />}
      <Bar />
    </>
  );
}

export function mountPanel() {
  const el = document.createElement("div");
  el.id = "demo-root";
  document.body.append(el);
  createRoot(el).render(
    <StrictMode>
      <Panel />
    </StrictMode>,
  );
}
