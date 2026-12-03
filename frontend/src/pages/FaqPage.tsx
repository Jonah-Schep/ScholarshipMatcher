import { type ReactNode, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import type { FaqId, ReturnTo } from "../components/InfoLink";

/* Plain-language answers to the questions students ask most. The numbers mirror `scholarmatch/matching/rubric.py`
 * (rubric-6) and `matching/hard_filter.py`: when either changes (a RUBRIC_VERSION bump), update this page too. */

interface Qa {
  id: FaqId; // the anchor InfoLink points at: /faq#<id>
  q: string;
  a: ReactNode;
}

const SECTIONS: { title: string; items: Qa[] }[] = [
  {
    title: "Your results",
    items: [
      {
        id: "chance",
        q: "How is the chance of winning worked out?",
        a: (
          <>
            <p>
              The chance is an <strong>estimate</strong>, not a statistic. Sponsors don't publish how many people
              apply, so ScholarMatch builds the number step by step from what the listing does say:
            </p>
            <ol>
              <li>
                <strong>Who can apply.</strong> A smaller pool starts higher: about 20% for one department at one
                school, 15% for one city or county, 10% for one school, 6% for one state, 4% for a few states and 1%
                for a nationwide award.
              </li>
              <li>
                <strong>Narrowing rules.</strong> Each extra limit (a field of study, first-generation only, need-based,
                a class year, a specific group and so on) raises it by a quarter, up to double.
              </li>
              <li>
                <strong>Number of awards.</strong> More winners means better odds: 10 awards about doubles the chance,
                100 or more about triples it.
              </li>
              <li>
                <strong>How well you fit.</strong> A strong fit multiplies it by 1.6, a moderate fit leaves it as is, a
                weak fit halves it.
              </li>
              <li>
                <strong>How sure we are you qualify.</strong> If some requirements can't be confirmed from your profile,
                the chance goes down (by up to half). If the award is limited to a group we can't confirm you belong to
                ("children of employees of …"), it is cut to a quarter.
              </li>
            </ol>
            <p>
              The result is kept between 0.5% and 90%. State programs that are given automatically to everyone who
              meets the rules (for example through the FAFSA) show 90%, or 60% while something still needs checking.
              Open "Why this match" on any card to see the inputs for that award.
            </p>
          </>
        ),
      },
      {
        id: "score",
        q: "What is the match score (the number next to the fit)?",
        a: (
          <>
            <p>A score out of 100 that adds up five parts:</p>
            <ul>
              <li><strong>Eligibility certainty (25):</strong> how many of the listing's requirements you clearly meet.</li>
              <li><strong>Profile fit (35):</strong> strong 35, moderate 24, weak 10.</li>
              <li><strong>Competition (20):</strong> smaller and narrower applicant pools score higher.</li>
              <li><strong>Effort (10):</strong> fewer hours to apply scores higher.</li>
              <li><strong>Award value (10):</strong> larger awards score higher; an unstated amount gets a middle score.</li>
            </ul>
            <p>"Best overall match" sorts by this score. The "Score breakdown" table on each card shows every part.</p>
            <p>
              Many short listings end up with the same score. Then the award where you clearly meet more of the stated
              requirements comes first, followed by the higher chance, a stated (and larger) amount, more overlap with
              your profile, and a stated (sooner) deadline. The same order decides which awards the AI reviews first.
            </p>
          </>
        ),
      },
      {
        id: "fit",
        q: "How is the fit (strong, moderate, weak) decided?",
        a: (
          <>
            <p>
              With AI review on, an AI agent reads the listing and your profile and says how well you match what the
              sponsor is looking for. It must back every point with a quote from the listing and a fact from your
              profile; a second, independent agent then tries to disprove each point. Claims without a real quote, or
              that don't hold up, are thrown out, which can only lower the rating, never raise it.
            </p>
            <p>
              In rule-based mode (no AI), fit comes from keyword overlap between your activities, interests, majors
              and essay themes and the listing. Rule-based mode never gives "strong": that needs a real reading.
            </p>
          </>
        ),
      },
      {
        id: "rules-only",
        q: "What does \u201cRules only\u201d mean on a card?",
        a: (
          <>
            <p>
              With AI review on, each run sends only the highest-ranked candidates (30 by default) to the AI reviewers,
              because reading every listing would take too long. The others still pass every rule check, so they stay
              in your list, after the reviewed ones, under "Checked by rules only".
            </p>
            <p>
              Their fit, score and chance come from the rules alone (keyword overlap, as in rule-based mode), so open
              the listing and judge the fit yourself. In rule-based mode there is no such limit.
            </p>
          </>
        ),
      },
      {
        id: "effort",
        q: "How is the effort in hours estimated?",
        a: (
          <>
            <p>
              Half an hour for the form, plus about 2.5 hours per essay, 1 hour per recommendation letter, 15 minutes
              for a transcript, 1.5 hours for an interview and 3 hours for a portfolio or audition.
            </p>
            <p>
              If one of your past essays can be reused, the essay time drops (to a quarter for a full reuse, to 60% for
              a partial one). Awards given automatically count as 15 minutes; awards covered by your school's general
              scholarship application count as 30 minutes.
            </p>
          </>
        ),
      },
      {
        id: "expected-value",
        q: "What does “expected value” mean?",
        a: (
          <p>
            The award amount times the estimated chance. A $1,000 award at 20% has an expected value of $200. It helps
            compare a likely small award with an unlikely large one. Awards with no stated amount have none.
          </p>
        ),
      },
    ],
  },
  {
    title: "Flags and missing results",
    items: [
      {
        id: "verify",
        q: "What does “Verify” mean?",
        a: (
          <>
            <p>
              Something in the listing could not be confirmed either way from your profile, or the listing gives few
              details. ScholarMatch keeps these awards instead of hiding them: an unclear requirement is not a "no".
              Open the listing and check the flagged points yourself before applying.
            </p>
            <p>The "Hide “verify”" button on the Matches page shows only awards with nothing left to check.</p>
          </>
        ),
      },
      {
        id: "missing",
        q: "Why isn't a scholarship I know about in my results?",
        a: (
          <>
            <p>An award is left out only when it definitely doesn't fit. The usual reasons:</p>
            <ul>
              <li>Its deadline has passed or the sponsor marked it as ended.</li>
              <li>It is for another state or a school you don't attend, or needs a higher GPA than yours.</li>
              <li>It is a loan, a reimbursement or a form, not a scholarship.</li>
              <li>
                It is not a single award: a link to a scholarship list, search site or advice page, or money for a
                university program rather than for students.
              </li>
              <li>It failed the scam screen.</li>
              <li>A stated requirement clearly doesn't match your profile (for example graduate students only).</li>
              <li>It isn't in the catalog. ScholarMatch covers a set of Virginia, North Carolina and South Carolina sources, not every scholarship.</li>
            </ul>
            <p>When a run finds nothing, the Matches page lists how many awards were excluded for each reason.</p>
          </>
        ),
      },
      {
        id: "scams",
        q: "How are scams filtered out?",
        a: (
          <p>
            Every listing is screened by fixed rules before anything else. Listings that charge an application fee, ask
            you to pay to apply, ask for card or bank details, promise a guaranteed award, or are sweepstakes or
            gambling promotions are never shown. Listings that ask for your Social Security number, sign you up for
            marketing or pressure you to "act now" are shown with a caution flag.
          </p>
        ),
      },
      {
        id: "varies",
        q: "Why does an amount say “Varies”?",
        a: (
          <p>
            The listing doesn't state an amount, or states $0. That usually means the amount changes year to year; it
            can also mean the listing is program support rather than a scholarship, in which case a flag says so.
          </p>
        ),
      },
    ],
  },
  {
    title: "Privacy and AI",
    items: [
      {
        id: "privacy",
        q: "What happens to my personal information?",
        a: (
          <>
            <p>
              Your profile is stored on this computer. When AI review is on, the AI only sees a reduced version: your
              name, contact details, county, city, high school, gender, ethnicity and disability are never sent.
            </p>
            <p>
              Your essays stay local too. The AI gets only short themes taken from them (with your name, town and
              school removed) and sees them as "Essay 1", "Essay 2", never by their file name.
            </p>
          </>
        ),
      },
      {
        id: "modes",
        q: "What is the difference between “AI review on” and “Rule-based mode”?",
        a: (
          <p>
            Both decide who qualifies with the same fixed rules. With AI review on, the best 30 candidates (by rule
            score) are also read by AI agents that look for requirements the rules missed and judge your fit, and the
            Advisor can answer questions. Everything else that passes the rules stays in your list too, after the
            reviewed ones, under "Checked by rules only". In rule-based mode no AI is used: matching still works, fit comes from keyword overlap, and the
            Advisor shows the stored details instead of chatting. The pill in the top bar shows which mode is active.
          </p>
        ),
      },
      {
        id: "ai-limits",
        q: "Can the AI decide the numbers or hide a scholarship?",
        a: (
          <p>
            No. The AI only gives a rating (strong, moderate, weak) with quoted evidence. Every number on a card comes
            from fixed formulas. If an AI agent fails or keeps giving answers that don't check out, the scholarship
            stays in your list with the more cautious rating and a flag.
          </p>
        ),
      },
    ],
  },
  {
    title: "Using ScholarMatch",
    items: [
      {
        id: "same-results",
        q: "Why didn't my results change when I ran matching again?",
        a: (
          <p>
            If your profile, the catalog and the date are the same, ScholarMatch returns the saved results so the same
            profile always gets the same answer. Change your profile, or tick "Re-run from scratch" before refreshing, to
            get a new run.
          </p>
        ),
      },
      {
        id: "sources",
        q: "Where do the scholarships come from, and how current are they?",
        a: (
          <p>
            From school scholarship portals (such as Virginia Tech, South Carolina and East Carolina), the South
            Carolina Commission on Higher Education, high-school counselor pages and a few hand-checked lists. The
            footer shows when the catalog was last updated. Listings can change, so always confirm the details and
            deadline on the sponsor's page before applying.
          </p>
        ),
      },
      {
        id: "advisor",
        q: "What can I ask the Advisor?",
        a: (
          <p>
            Questions about one scholarship at a time: what it asks for, whether one of your essays could be reused, or
            why it got its score. Answers are based on that listing and its score breakdown. Use "Ask the advisor" on
            a card to start. In rule-based mode the Advisor can't chat; it shows what the app already knows about the
            award instead.
          </p>
        ),
      },
    ],
  },
];

export function FaqPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const from = (location.state as { from?: ReturnTo } | null)?.from;
  const target = decodeURIComponent(location.hash.slice(1));
  const [open, setOpen] = useState<Set<string>>(() => new Set(target ? [target] : []));

  // Arriving from an info icon: open that answer and bring it into view.
  useEffect(() => {
    if (!target) return;
    setOpen((o) => new Set(o).add(target));
    requestAnimationFrame(() => {
      const item = document.getElementById(target);
      item?.scrollIntoView({ block: "start" });
      // Put keyboard focus on the opened answer, so Tab and screen readers continue from there (WCAG 2.4.3).
      item?.querySelector("summary")?.focus({ preventScroll: true });
    });
  }, [target]);

  const toggle = (id: string, isOpen: boolean) =>
    setOpen((o) => {
      const next = new Set(o);
      if (isOpen) next.add(id);
      else next.delete(id);
      return next;
    });

  return (
    <section className="faq">
      {from && (
        <div className="faq-back">
          <button
            onClick={() =>
              navigate(from.path, {
                state: { restore: { scrollY: from.scrollY, card: from.card, view: from.view, faq: from.faq } },
              })
            }
          >
            <span aria-hidden="true">←</span> Back to {from.label}
          </button>
        </div>
      )}
      <h1>Questions and answers</h1>
      <p className="muted">How ScholarMatch finds, filters and scores scholarships, in plain language.</p>
      {SECTIONS.map((s) => (
        <div key={s.title}>
          <h2 className="kicker">{s.title}</h2>
          {s.items.map((it) => (
            <details
              key={it.id}
              id={it.id}
              className={it.id === target ? "target" : ""}
              open={open.has(it.id)}
              onToggle={(e) => toggle(it.id, e.currentTarget.open)}
            >
              <summary>{it.q}</summary>
              <div className="faq-answer">{it.a}</div>
            </details>
          ))}
        </div>
      ))}
    </section>
  );
}
