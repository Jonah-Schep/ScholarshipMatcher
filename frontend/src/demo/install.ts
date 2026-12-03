// Demo mode: answer the app's /api calls in the browser from a recorded real run, so every page renders exactly as it
// does against the API, with no backend and no waiting. Only `fetch` and `EventSource` for /api are replaced.
import type { Job, ProfileIn, Schemas } from "../api/client";
import { recordedRun, REC, resultFor } from "./recording";
import { getState, jobNow, type RunClock, runId, settle, update } from "./store";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const missing = (what: string) => json({ detail: `${what} not found.` }, 404);
const wait = (ms: number) => new Promise((r) => window.setTimeout(r, ms));

function profileOut(pid: string) {
  const p = getState().profiles[pid];
  if (!p) return null;
  return {
    profile: { ...REC.profile.profile, ...p.profile, profile_id: pid, essays: p.essays.length ? REC.profile.profile.essays : [] },
    essays: p.essays,
  };
}

function finishedRun(pid: string, query: URLSearchParams) {
  const clock = getState().clock;
  if (clock?.pid === pid) settle(clock);
  if (!getState().finished.includes(pid)) return null;
  const view = recordedRun(query.get("sort"), query.get("hide_unverified") === "true");
  const limit = Number(query.get("limit") ?? 5000);
  return { ...view, profile_id: pid, stale: false, results: view.results.slice(0, limit) };
}

function job(id: string): Job | null {
  const c = getState().clock;
  return c && c.jobId === id ? settle(c) : null;
}

async function handle(method: string, path: string, query: URLSearchParams, req: Request): Promise<Response> {
  const parts = path.replace(/^\/api\//, "").split("/").map(decodeURIComponent);
  const [a, pid = "", b, c] = parts;
  const rest = parts.slice(3).join("/");

  if (a === "health") return json(REC.health);
  if (a === "meta") return json(REC.meta);
  if (a === "catalog") return json(REC.catalog_stats);
  if (a === "jobs") {
    const j = job(pid);
    return j ? json(j) : missing("Job");
  }
  if (a === "runs" && b === "audit") return json(REC.audit);
  if (a === "scholarships") {
    const key = parts.slice(1).join("/");
    return REC.scholarships[key] ? json(REC.scholarships[key]) : missing("Scholarship");
  }
  if (a !== "profiles") return missing("Route");
  if (!pid) return json(Object.keys(getState().profiles).sort());

  if (b === undefined) {
    if (method === "GET") return json(profileOut(pid) ?? { detail: "Profile not found." }, profileOut(pid) ? 200 : 404);
    if (method === "PUT") {
      const body = (await req.json()) as ProfileIn;
      await wait(400);
      update((s) => ({ profiles: { ...s.profiles, [pid]: { profile: body, essays: s.profiles[pid]?.essays ?? [] } } }));
      return json(profileOut(pid));
    }
    if (method === "DELETE") {
      update((s) => {
        const { [pid]: _gone, ...profiles } = s.profiles;
        return { profiles, finished: s.finished.filter((x) => x !== pid), clock: s.clock?.pid === pid ? null : s.clock };
      });
      return new Response(null, { status: 204 });
    }
  }

  if (b === "essays") {
    const stored = getState().profiles[pid];
    if (!stored) return missing("Profile");
    if (method === "POST") {
      const files = (await req.formData()).getAll("files") as File[];
      await wait(Math.min(4000, REC.essay_seconds * 1000)); // the AI reads the essay for themes
      const recorded = REC.essay_upload.essays;
      const essays = files.map((f, i) => ({ ...recorded[i % recorded.length]!, index: stored.essays.length + i, title: f.name }));
      const all = [...stored.essays, ...essays];
      update((s) => ({ profiles: { ...s.profiles, [pid]: { ...stored, essays: all } } }));
      return json({ ...profileOut(pid), warnings: [] });
    }
    if (method === "DELETE") {
      const all = stored.essays.filter((e) => e.index !== Number(c)).map((e, i) => ({ ...e, index: i }));
      update((s) => ({ profiles: { ...s.profiles, [pid]: { ...stored, essays: all } } }));
      return json(profileOut(pid));
    }
  }

  if (b === "runs" && c === "latest") {
    const run = finishedRun(pid, query);
    return run ? json(run) : missing("Run");
  }
  if (b === "runs" && method === "POST") {
    const { force } = (await req.json().catch(() => ({}))) as { force?: boolean };
    const s = getState();
    if (s.clock?.pid === pid && jobNow(s.clock).state === "running") return json(jobNow(s.clock), 202);
    const jobId = Math.random().toString(16).slice(2, 14);
    // Like the API: an unchanged profile gets its finished run back at once unless "re-run from scratch" is ticked.
    if (s.finished.includes(pid) && !force)
      return json({ job_id: jobId, profile_id: pid, state: "done", message: "Done.", fraction: 1, run_id: runId(), error: null }, 202);
    const clock: RunClock = { jobId, pid, startedAt: Date.now(), seconds: s.seconds, pausedAt: null, pausedFor: 0 };
    update((st) => ({ clock, finished: st.finished.filter((x) => x !== pid), drawer: true })); // show the agents
    return json({ ...jobNow(clock), state: "queued", message: "Waiting to start…" }, 202);
  }

  if (b === "saved") {
    const list = getState().saved[pid] ?? [];
    const put = (items: Schemas["SavedOut"][]) => update((s) => ({ saved: { ...s.saved, [pid]: items } }));
    const key = parts.slice(3).join("/");
    if (method === "GET") return json(list);
    if (method === "PUT") {
      const body = (await req.json().catch(() => ({}))) as { status?: string; note?: string };
      const old = list.find((x) => x.key === key);
      const item = {
        key, status: body.status ?? "interested", note: body.note ?? "", ended: false,
        saved_at: old?.saved_at ?? new Date().toISOString(),
        snapshot: (old?.snapshot ?? resultFor(key) ?? {}) as Record<string, unknown>,
      };
      put(old ? list.map((x) => (x.key === key ? item : x)) : [...list, item]);
      return json(item);
    }
    if (method === "DELETE") {
      put(list.filter((x) => x.key !== key));
      return new Response(null, { status: 204 });
    }
  }

  if (b === "chat") {
    const id = `${pid}|${rest}`;
    const turns = getState().chat[id] ?? [];
    if (method === "GET") return json(turns);
    const { question } = (await req.json()) as { question: string };
    const recorded = REC.chat[rest] ?? Object.values(REC.chat)[0] ?? [];
    const at = recorded.findIndex((t) => t.role === "user" && t.content.trim().toLowerCase() === question.trim().toLowerCase());
    const answer =
      at >= 0 && recorded[at + 1]?.role === "assistant" && REC.chat[rest]
        ? recorded[at + 1]!.content
        : "(Demo mode replays a recorded session, so only the suggested questions for the top match have recorded " +
          "answers. In the live app the advisor answers any question about this listing.)";
    await wait(1800);
    const n = turns.length;
    update((s) => ({
      chat: { ...s.chat, [id]: [...turns, { id: n + 1, role: "user", content: question }, { id: n + 2, role: "assistant", content: answer }] },
    }));
    return json({ answer });
  }
  return missing("Route");
}

/** Server-sent events for a replayed job: "progress" whenever the message changes, then "done". */
class DemoEventSource extends EventTarget {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSED = 2;
  readonly CONNECTING = 0;
  readonly OPEN = 1;
  readonly CLOSED = 2;
  readyState = 1;
  onmessage = null;
  onerror = null;
  onopen = null;
  withCredentials = false;
  private timer: number;
  private last = "";

  constructor(public readonly url: string) {
    super();
    const id = url.split("/").at(-2) ?? "";
    this.timer = window.setInterval(() => {
      const j = job(id);
      if (!j) return;
      const sig = `${j.state}|${j.message}|${j.fraction}`;
      if (sig === this.last) return;
      this.last = sig;
      this.dispatchEvent(new MessageEvent(j.state === "done" ? "done" : "progress", { data: JSON.stringify(j) }));
      if (j.state === "done") this.close();
    }, 150);
  }

  close() {
    window.clearInterval(this.timer);
    this.readyState = 2;
  }
}

export function install() {
  const realFetch = window.fetch.bind(window);
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(input, init);
    const url = new URL(req.url, window.location.href);
    if (url.origin !== window.location.origin || !url.pathname.startsWith("/api/")) return realFetch(input, init);
    return handle(req.method, url.pathname, url.searchParams, req);
  };
  const RealEventSource = window.EventSource;
  window.EventSource = new Proxy(RealEventSource, {
    construct(target, args: [string | URL, EventSourceInit?]) {
      const url = String(args[0]);
      return url.includes("/api/jobs/") ? new DemoEventSource(url) : new target(...args);
    },
    get: (target, prop) => (prop === "CLOSED" ? 2 : Reflect.get(target, prop)),
  });
  void import("./panel").then((m) => m.mountPanel());
}
