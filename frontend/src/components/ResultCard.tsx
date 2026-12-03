import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import type { MatchResult } from "../api/client";
import { cardDomId, type FaqId, InfoLink, type View } from "./InfoLink";
import { amountLabel, daysUntil, dueIn, fitLabel, pct, shortDate } from "../lib";

const MARK = { pass: "✓", fail: "✕", unknown: "?" } as const;

/** A file name as a short label: "“Priya_robotics_essay.txt”" → "Priya robotics essay". */
const essayName = (title: string) =>
  title.replace(/[“”"]/g, "").replace(/\.(txt|pdf|docx?|md)$/i, "").replaceAll("_", " ").trim();

/** One match, compact: the four facts a student decides on, with the reasons one click away.
 * Text arrives with the student's own essay titles already shown (the API's `for_display`). */
export function ResultCard({
  r,
  pid,
  asOf,
  reviewCap,
  saved,
  onToggleSave,
  view,
  startOpen = false,
}: {
  r: MatchResult;
  pid: string;
  asOf: string;
  /** How many items the AI reviewers read in this run (for the note on items below that cap). */
  reviewCap: number;
  saved: boolean;
  onToggleSave: () => void;
  /** The Matches page's filters and sort, so the FAQ's back button can restore them. */
  view?: View;
  /** Open "Why this match" on mount (returning from the FAQ to this card). */
  startOpen?: boolean;
}) {
  const details = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (startOpen && details.current) details.current.open = true;
  }, [startOpen]);
  const info = (faq: FaqId, about: string) => (
    <InfoLink faq={faq} about={about} card={r.scholarship_key} cardName={r.name} view={view} />
  );
  const j = r.judgement;
  const flags = r.flags ?? [];
  const days = daysUntil(r.deadline, asOf);
  const essays = r.requirements?.essay_count;
  const reuse = j && (j.essay_reuse === "full" || j.essay_reuse === "partial") && j.reusable_essay_title;
  const amount = amountLabel(r.amount_display, r.amount_value);
  const req = Object.entries(r.requirements ?? {}).filter(
    ([, v]) => v !== null && v !== false && !(Array.isArray(v) && v.length === 0),
  );

  return (
    <article className="match" id={cardDomId(r.scholarship_key)}>
      <div className="match-head">
        <div>
          {r.general_application ? (
            <span className="fit strong">General application</span>
          ) : (
            <>
              <span className={`fit ${j?.fit === "strong" && !r.below_cap ? "strong" : ""} ${r.below_cap ? "rules" : ""}`}>
                {r.below_cap ? "Rules only" : fitLabel(r)} · {Math.round(r.match_score)}
              </span>
              {r.below_cap ? info("rules-only", "rules-only matches") : info("score", "the fit and match score")}
            </>
          )}
          <h2>{r.url ? <a href={r.url} target="_blank" rel="noreferrer">{r.name}</a> : r.name}</h2>
          <p className="sub">
            {r.sponsor || r.source}
            {amount !== "Varies" && ` · ${amount}`}
          </p>
        </div>
        <button
          className={`icon ${saved ? "on" : ""}`}
          onClick={onToggleSave}
          aria-pressed={saved}
          aria-label={`Save ${r.name}`}
          title={saved ? "Saved" : "Save"}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill={saved ? "currentColor" : "none"} stroke="currentColor"
            strokeWidth="2" strokeLinejoin="round" aria-hidden="true">
            <path d="M6 3h12v18l-6-4-6 4z" />
          </svg>
        </button>
      </div>

      <dl className="facts">
        <div>
          <dt>Chance {info("chance", "the chance estimate")}</dt>
          <dd>{r.general_application ? "—" : pct(r.win_probability)}</dd>
        </div>
        <div><dt>Effort {info("effort", "the effort estimate")}</dt><dd>{r.effort_hours < 1 ? "<1" : Math.round(r.effort_hours)} h</dd></div>
        <div><dt>Essays</dt><dd>{essays ?? "—"}</dd></div>
        <div>
          <dt>Due</dt>
          {days !== null && days <= 14 ? (
            <dd className="urgent">
              {shortDate(r.deadline)}
              <span className="due-in">{dueIn(days)}</span>
            </dd>
          ) : (
            <dd>{shortDate(r.deadline)}</dd>
          )}
        </div>
      </dl>

      {r.general_application && (
        <p className="small general-note">
          <span className="tag">Start here</span> One application that puts you in the running for most of this
          school's scholarships, which are not listed one by one. Complete it first; the chance estimate does not
          apply.
        </p>
      )}

      {(flags.length > 0 || reuse) && (
        <div className="tags">
          {flags.length > 0 && (
            <span className="tag-with-info">
              <span className="tag warn">Verify · {flags.length}</span>
              {info("verify", "“Verify” flags")}
            </span>
          )}
          {reuse && <span className="tag" title={reuse}>Reuse “{essayName(reuse)}”</span>}
        </div>
      )}

      <details ref={details}>
        <summary>Why this match</summary>
        {r.below_cap && (
          <p className="small rules-note">
            Not reviewed by the AI agents: it ranked below the top {reviewCap} on the rule-based pre-score. The fit,
            score and chance below come from the rules alone. {info("rules-only", "rules-only matches")}
          </p>
        )}
        {j?.summary && <p className="small">{j.summary}</p>}
        {flags.length > 0 && (
          <ul className="flags">
            {flags.map((f, i) => (
              <li key={i}>{f}</li>
            ))}
          </ul>
        )}

        {j && j.fit_evidence.length > 0 && (
          <>
            <h3 className="kicker">What they want · what you have</h3>
            <div className="evidence">
              {j.fit_evidence.map((e, i) => (
                <figure key={i}>
                  <blockquote>“{e.scholarship_quote}”</blockquote>
                  <figcaption className={e.student_evidence ? "" : "gap"}>
                    {e.student_evidence ? `You: ${e.student_evidence}` : `Gap: ${e.criterion}`}
                  </figcaption>
                </figure>
              ))}
            </div>
          </>
        )}

        {(r.hard_checks ?? []).length > 0 && (
          <>
            <h3 className="kicker">Eligibility checks {info("verify", "unconfirmed requirements")}</h3>
            <ul className="plain checklist">
              {r.hard_checks!.map((h, i) => (
                <li key={i}>
                  <span className={`mark ${h.result}`} aria-label={h.result}>{MARK[h.result]}</span>
                  <span><strong>{h.name}</strong> — {h.detail}</span>
                </li>
              ))}
            </ul>
          </>
        )}

        <h3 className="kicker">Score breakdown {info("score", "the match score")}</h3>
        <div className="scroll">
          <table>
            <tbody>
              {(r.rubric ?? []).map((l) => (
                <tr key={l.dimension}>
                  <td>{l.dimension}</td>
                  <td className="num nowrap">{l.points} / {l.max_points}</td>
                  <td className="muted">{l.why}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted small">
          Chance is an estimate, not a statistic.
          {r.expected_value != null && (
            <> Expected value {amountLabel(undefined, r.expected_value)} {info("expected-value", "expected value")}.</>
          )}
          {req.length > 0 &&
            ` Needs: ${req.map(([k, v]) => `${k.replaceAll("_", " ")}${typeof v === "number" ? ` ${v}` : Array.isArray(v) ? ` (${v.join(", ")})` : ""}`).join(", ")}.`}
        </p>

        <div className="match-actions">
          {r.url && (
            <a className="button primary" href={r.url} target="_blank" rel="noreferrer">
              Open listing
            </a>
          )}
          <Link className="button" to={`/p/${pid}/advisor/${encodeURIComponent(r.scholarship_key)}`}>
            Ask the advisor
          </Link>
        </div>
      </details>
    </article>
  );
}
