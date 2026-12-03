import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";

/** Anchors of the FAQ answers (`id` on each item in FaqPage). */
export type FaqId =
  | "chance" | "score" | "fit" | "rules-only" | "effort" | "expected-value"
  | "verify" | "missing" | "scams" | "varies"
  | "privacy" | "modes" | "ai-limits"
  | "same-results" | "sources" | "advisor";

/** Page state a page can hand to the FAQ and get back (Matches: filter, sort, …). */
export type View = Record<string, string | number | boolean>;

/** Where an info icon was clicked, so the FAQ's back button can return there. */
export interface ReturnTo {
  path: string;
  label: string;
  scrollY: number;
  card?: string; // scholarship key of the card the icon was on
  view?: View;
  faq?: FaqId; // the answer the icon opened, so focus can go back to that icon
}

export type Restore = Pick<ReturnTo, "scrollY" | "card" | "view" | "faq">;

/** DOM id of a scholarship card, so the page can scroll back to it. */
export const cardDomId = (key: string) => `card-${encodeURIComponent(key)}`;

const PAGE_LABELS: Record<string, string> = {
  matches: "your matches",
  saved: "saved scholarships",
  advisor: "the advisor",
  profile: "your profile",
  data: "Data & audit",
};

/** A small "i" that opens the FAQ answer for what it sits next to, remembering where the student was. */
export function InfoLink({
  faq,
  about,
  card,
  cardName,
  view,
}: {
  faq: FaqId;
  /** What it explains, for screen readers and the tooltip: "the chance", "the match score", … */
  about: string;
  card?: string;
  cardName?: string;
  view?: View;
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const page = location.pathname.split("/")[3] ?? "";
  const label = cardName ?? PAGE_LABELS[page] ?? "the previous page";

  return (
    <a
      className="info"
      href={`/faq#${faq}`}
      title={`About ${about} (FAQ)`}
      aria-label={`About ${about}: open the FAQ`}
      onClick={(e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return; // new tab: let the browser handle it
        e.preventDefault();
        e.stopPropagation(); // inside a <summary>: don't toggle it on the way out
        const from: ReturnTo = { path: location.pathname + location.search, label, scrollY: window.scrollY, card, view, faq };
        navigate(`/faq#${faq}`, { state: { from } });
      }}
    >
      <svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true">
        <circle cx="8" cy="8" r="7" fill="none" stroke="currentColor" strokeWidth="1.4" />
        <circle cx="8" cy="4.9" r="0.95" fill="currentColor" />
        <path d="M8 7.2v4.6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
    </a>
  );
}

/** What the FAQ's back button asked this page to restore, read once on mount. Once `ready` (the page's data has
 * rendered), scrolls back to the card or the old scroll position, then clears the request so a reload starts fresh. */
export function useRestore(ready: boolean): Restore | undefined {
  const location = useLocation();
  const navigate = useNavigate();
  const [restore] = useState(() => (location.state as { restore?: Restore } | null)?.restore);
  const done = useRef(false);

  useEffect(() => {
    if (!ready || !restore || done.current) return;
    done.current = true;
    requestAnimationFrame(() => {
      const el = restore.card ? document.getElementById(cardDomId(restore.card)) : null;
      if (el) el.scrollIntoView({ block: "start" });
      else window.scrollTo(0, restore.scrollY);
      // Keyboard focus goes back to the icon that opened the FAQ (WCAG 2.4.3), without moving the page again.
      if (restore.faq) {
        const selector = `a.info[href="/faq#${restore.faq}"]`;
        const icon =
          (el ?? document.querySelector("main"))?.querySelector<HTMLElement>(selector) ??
          document.querySelector<HTMLElement>(selector); // the header's mode icon
        icon?.focus({ preventScroll: true });
      }
    });
    navigate(location.pathname + location.search, { replace: true, state: null });
  }, [ready, restore, navigate, location.pathname, location.search]);

  return restore;
}
