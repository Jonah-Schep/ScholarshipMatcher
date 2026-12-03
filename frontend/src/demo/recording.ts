// The recorded run that demo mode replays (made by scripts/record_demo.py from a real run through the real API).
import type { Health, Meta, ProfileOut, RunView, Schemas } from "../api/client";
import raw from "./recording.json";

export interface AgentCall {
  role: string; // extractor | filter | scorer | verifier
  start: number; // seconds after the run started
  end: number;
  key: string | null; // the scholarship the call was about
  output: Record<string, unknown>;
}

export interface AuditRow {
  agent: string;
  event: string;
  detail: unknown;
  [k: string]: unknown;
}

export interface Recording {
  recorded_at: string;
  provider: string;
  health: Health;
  meta: Meta;
  catalog_stats: Record<string, unknown>;
  essay_upload: Schemas["EssayUploadOut"];
  essay_seconds: number;
  sample_essay: { title: string; text: string };
  progress: { t: number; message: string; fraction: number }[];
  run_seconds: number;
  runs: Record<string, RunView>; // "<sort>|<hide_unverified>"
  audit: AuditRow[];
  agent_calls: AgentCall[];
  scholarships: Record<string, Schemas["Scholarship"]>;
  profile: ProfileOut;
  chat: Record<string, Schemas["ChatTurn"][]>;
  names?: Record<string, string>; // every scholarship an agent looked at, incl. ones an agent dropped
}

export const REC = raw as unknown as Recording;

/** The run as the API showed it, for a sort order and the "hide verify" toggle. */
export function recordedRun(sort: string | null, hide: boolean): RunView {
  const first = REC.meta.sorts[0] ?? "";
  return REC.runs[`${sort ?? first}|${hide}`] ?? REC.runs[`${first}|${hide}`] ?? Object.values(REC.runs)[0]!;
}

/** The scholarships the agents reviewed, in the order the agents started on them. */
export function reviewedOrder(): string[] {
  const seen: string[] = [];
  for (const c of REC.agent_calls) if (c.key && !seen.includes(c.key)) seen.push(c.key);
  return seen;
}

export const resultFor = (key: string) => recordedRun(null, false).results.find((r) => r.scholarship_key === key);

/** A scholarship's name, also for ones the agents dropped (they are not in the results). */
export const nameFor = (key: string) =>
  REC.names?.[key] ?? resultFor(key)?.name ?? recordedRun(null, false).exclusions.find((e) => e.scholarship_key === key)?.name ?? key;
