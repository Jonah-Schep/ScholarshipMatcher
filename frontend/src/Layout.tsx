import { useCallback, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate, useOutletContext, useParams } from "react-router-dom";
import { api, type Health, type Meta, unwrap } from "./api/client";
import { InfoLink } from "./components/InfoLink";
import { useLoad } from "./lib";
import { THEMES, type ThemeId, useTheme } from "./theme";

export interface AppContext {
  meta: Meta;
  health: Health;
  profiles: string[];
  refreshProfiles: () => Promise<void>;
  refreshHealth: () => Promise<void>;
  /** Read a short message to screen-reader users (polite live region): "Saved X", "5 scholarships shown". */
  announce: (message: string) => void;
}

export const useApp = () => useOutletContext<AppContext>();

export const PROFILE_ID = /^[a-z0-9_-]{1,40}$/;
const PAGES = [
  ["matches", "Matches"],
  ["saved", "Saved"],
  ["advisor", "Advisor"],
  ["profile", "Profile"],
  ["data", "Data & audit"],
] as const;

/** The browser tab's title for a path: "Matches · priya · ScholarMatch" (WCAG 2.4.2). */
export function pageTitle(pathname: string): string {
  const [, p, pid, page] = pathname.split("/");
  if (p === "faq") return "FAQ · ScholarMatch";
  if (p === "p" && pid) {
    const label = PAGES.find(([path]) => path === page)?.[1] ?? "Matches";
    return `${label} · ${decodeURIComponent(pid)} · ScholarMatch`;
  }
  return "ScholarMatch · Scholarships you can actually win";
}

/** Per-page title, and on every page change (not the first load) focus moves to <main> so keyboard and screen-reader
 * users start at the new content, not on the nav link they pressed. Pages that know better (the FAQ opening an
 * answer, a page restoring a card) move focus again afterwards. */
function usePageChange(main: React.RefObject<HTMLElement | null>, announce: (m: string) => void) {
  const { pathname } = useLocation();
  const first = useRef(true);
  useEffect(() => {
    const title = pageTitle(pathname);
    document.title = title;
    if (first.current) {
      first.current = false;
      return;
    }
    main.current?.focus({ preventScroll: true });
    announce(title.replace(/ · ScholarMatch.*$/, ""));
  }, [pathname, main, announce]);
}

export function Layout() {
  const { pid } = useParams();
  const [theme, setTheme] = useTheme();
  const navigate = useNavigate();
  const meta = useLoad(() => unwrap(api.GET("/api/meta")), []);
  const health = useLoad(() => unwrap(api.GET("/api/health")), []);
  const profiles = useLoad(() => unwrap(api.GET("/api/profiles")), []);

  const ready = meta.data && health.data && profiles.data;
  const failed = meta.error ?? health.error ?? profiles.error;
  const known = profiles.data ?? [];
  const [message, setMessage] = useState("");
  const announce = useCallback((m: string) => {
    // Clear first so the same words twice ("Saved X", then again later) are read again.
    setMessage("");
    window.setTimeout(() => setMessage(m), 50);
  }, []);
  const main = useRef<HTMLElement>(null);
  usePageChange(main, announce);

  return (
    <div className="app">
      <a className="skip-link" href="#main" onClick={(e) => { e.preventDefault(); main.current?.focus(); }}>
        Skip to content
      </a>
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="brand">
            Scholar<span>Match</span>
          </Link>

          {pid && (
            <nav className="nav" aria-label="Main">
              {PAGES.map(([path, label]) => (
                <NavLink key={path} to={`/p/${pid}/${path}`}>
                  {label}
                </NavLink>
              ))}
            </nav>
          )}

          <div className="topbar-right">
            <NavLink to="/faq" className="faq-link">
              FAQ
            </NavLink>
            {health.data && (
              <span
                className={`pill ${health.data.llm_available ? "on" : ""}`}
                title={
                  health.data.llm_available
                    ? `AI agents on · ${health.data.llm_name}`
                    : "No LLM provider configured: matching works, AI fit review and chat are off."
                }
              >
                <span className="dot" />
                {health.data.llm_available ? "AI review on" : "Rule-based mode"}
                <InfoLink faq="modes" about="AI review and rule-based mode" />
              </span>
            )}
            <label>
              <span className="sr-only">Profile</span>
              <select
                className="profile-select"
                value={pid && known.includes(pid) ? pid : ""}
                onChange={(e) => {
                  const v = e.target.value;
                  if (v === "__new") navigate("/");
                  else if (v) navigate(`/p/${v}/matches`);
                }}
              >
                <option value="">{pid && !known.includes(pid) ? `${pid} (not saved yet)` : "Choose profile…"}</option>
                {known.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
                <option value="__new">+ New profile…</option>
              </select>
            </label>
            <label>
              <span className="sr-only">Colour theme</span>
              <select
                className="profile-select theme-select"
                value={theme}
                onChange={(e) => setTheme(e.target.value as ThemeId)}
              >
                {THEMES.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
      </header>

      <main className="content" id="main" ref={main} tabIndex={-1}>
        {failed ? (
          <div className="notice error" role="alert">
            <strong>Can't reach the ScholarMatch API.</strong> Start it with <code>python -m scholarmatch.api</code>{" "}
            from the project folder, then reload. ({failed}) To show the app without it, <a href="/demo">open the demo</a>.
          </div>
        ) : !ready ? (
          <p className="muted">Loading…</p>
        ) : (
          <Outlet
            // A new profile in the URL mounts fresh pages: no matches, form edits or chat from the previous profile.
            key={pid ?? ""}
            context={
              {
                meta: meta.data!,
                health: health.data!,
                profiles: known,
                refreshProfiles: profiles.reload,
                refreshHealth: health.reload,
                announce,
              } satisfies AppContext
            }
          />
        )}
      </main>

      <div className="sr-only" role="status" aria-live="polite">
        {message}
      </div>

      {health.data && (
        <footer className="footer">
          <div className="footer-inner">
            <span>
              Catalog: {health.data.catalog_total.toLocaleString("en-US")} scholarships
              {health.data.catalog_updated && ` · updated ${health.data.catalog_updated.slice(0, 10)}`} · VA · NC · SC
            </span>
            <span>
              {/* The topbar's mode pill has no room on a phone; say it here instead. */}
              <span className="mobile-only">{health.data.llm_available ? "AI review on" : "Rule-based mode"} · </span>
              Your profile stays on this computer.
            </span>
          </div>
        </footer>
      )}
    </div>
  );
}
