// Demo state: what the mock API "stores" (profiles, saved items, chats) and the clock of the run being replayed.
// Kept in sessionStorage so a page reload in the middle of a talk carries on; "Reset demo" clears it.
// Run time is computed from the wall clock, not from timers, so the replay survives reloads and can be paused.
import type { Job, ProfileIn, Schemas } from "../api/client";
import { DEMO_FLAG } from "./flag";
import { REC } from "./recording";

export interface StoredProfile {
  profile: ProfileIn;
  essays: Schemas["EssayOut"][];
}

export interface RunClock {
  jobId: string;
  pid: string;
  startedAt: number; // ms
  seconds: number; // how long the replay takes
  pausedAt: number | null;
  pausedFor: number; // ms spent paused before pausedAt
}

export interface DemoState {
  profiles: Record<string, StoredProfile>;
  saved: Record<string, Schemas["SavedOut"][]>;
  chat: Record<string, Schemas["ChatTurn"][]>; // "<pid>|<key>"
  finished: string[]; // profiles with a finished run
  clock: RunClock | null;
  seconds: number; // replay length the presenter picked
  drawer: boolean; // "Behind the scenes" open
}

const KEY = "scholarmatch.demo";
const fresh = (): DemoState => ({
  profiles: {}, saved: {}, chat: {}, finished: [], clock: null, seconds: 60, drawer: false,
});

function load(): DemoState {
  try {
    const s = sessionStorage.getItem(KEY);
    if (s) return { ...fresh(), ...(JSON.parse(s) as Partial<DemoState>) };
  } catch {
    /* fall through */
  }
  return fresh();
}

let state = load();
const listeners = new Set<() => void>();

export const getState = () => state;

export function update(patch: Partial<DemoState> | ((s: DemoState) => Partial<DemoState>)) {
  state = { ...state, ...(typeof patch === "function" ? patch(state) : patch) };
  try {
    sessionStorage.setItem(KEY, JSON.stringify(state));
  } catch {
    /* storage blocked: the demo still runs, it just won't survive a reload */
  }
  listeners.forEach((l) => l());
}

export function subscribe(l: () => void) {
  listeners.add(l);
  return () => void listeners.delete(l);
}

/** Forget the demo's profiles, saved items, chats and run (and the app's remembered job ids). */
function clearDemo() {
  try {
    for (const k of Object.keys(sessionStorage)) if (k === KEY || k.startsWith("scholarmatch.job.")) sessionStorage.removeItem(k);
  } catch {
    /* ignore */
  }
  state = fresh();
}

/** Start the demo over. */
export function reset() {
  clearDemo();
  window.location.assign("/");
}

/** Leave demo mode: this tab goes back to the real app and its real profiles. */
export function exitDemo() {
  clearDemo();
  try {
    sessionStorage.removeItem(DEMO_FLAG);
  } catch {
    /* ignore */
  }
  window.location.assign("/");
}

// --- The replay clock -------------------------------------------------------------------------------------------

/** Seconds of replay so far (stops while paused). */
export function elapsed(c: RunClock, now = Date.now()): number {
  return ((c.pausedAt ?? now) - c.startedAt - c.pausedFor) / 1000;
}

const AGENTS_START = REC.progress.find((p) => p.message.startsWith("Agents reviewing"))?.t ?? 0;
const RUN_END = REC.run_seconds;

/** Replay seconds → recorded seconds. The steps before the agents start take a second or two in a real run, so each
 * gets an equal slice of the first few replay seconds (long enough to read); the agents' part is scaled to fit. */
export function recordedTime(t: number, seconds: number): number {
  const pre = REC.progress.filter((p) => p.t < AGENTS_START);
  const intro = Math.min(6, seconds * 0.15);
  const anchors: [number, number][] = pre.map((p, i) => [(i * intro) / Math.max(1, pre.length), p.t]);
  anchors.push([intro, AGENTS_START], [seconds, RUN_END]);
  if (t <= 0) return 0;
  for (let i = 1; i < anchors.length; i++) {
    const [d0, r0] = anchors[i - 1]!;
    const [d1, r1] = anchors[i]!;
    if (t <= d1) return d1 === d0 ? r1 : r0 + ((t - d0) / (d1 - d0)) * (r1 - r0);
  }
  return RUN_END;
}

export const runId = () => Object.values(REC.runs)[0]?.run_id ?? "demo";

/** The job as GET /api/jobs/{id} would show it at this moment. */
export function jobNow(c: RunClock): Job {
  const t = recordedTime(elapsed(c), c.seconds);
  const base = { job_id: c.jobId, profile_id: c.pid, error: null };
  if (t >= RUN_END) return { ...base, state: "done", message: "Done.", fraction: 1, run_id: runId() };
  const step = [...REC.progress].reverse().find((p) => p.t <= t) ?? REC.progress[0]!;
  return { ...base, state: "running", message: step.message, fraction: step.fraction, run_id: null };
}

/** Mark a finished replay, so the profile has a run to show. Returns the job. */
export function settle(c: RunClock): Job {
  const job = jobNow(c);
  if (job.state === "done" && !state.finished.includes(c.pid)) update((s) => ({ finished: [...s.finished, c.pid] }));
  return job;
}

export function setPaused(paused: boolean) {
  const c = state.clock;
  if (!c || (c.pausedAt !== null) === paused) return;
  const now = Date.now();
  update({ clock: paused ? { ...c, pausedAt: now } : { ...c, pausedFor: c.pausedFor + now - c.pausedAt!, pausedAt: null } });
}

/** Jump to the end of the run. */
export function finishNow() {
  const c = state.clock;
  if (!c) return;
  update({ clock: { ...c, startedAt: Date.now() - c.seconds * 1000 - 1000, pausedAt: null, pausedFor: 0 } });
}
