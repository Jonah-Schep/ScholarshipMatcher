import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError, unwrap } from "../api/client";
import { InfoLink, useRestore } from "../components/InfoLink";
import { useApp } from "../Layout";
import { errorText, useLoad } from "../lib";

const STARTERS = ["What should I do first?", "Which of my essays could I reuse?", "Why did this get its score?"];

type Turn = { id: number; role: string; content: string };

export function AdvisorPage() {
  const { pid = "", key: rawKey } = useParams();
  const navigate = useNavigate();
  const { health } = useApp();

  // The scholarships worth asking about: the latest matches plus anything saved.
  const options = useLoad(async () => {
    const [run, saved] = await Promise.all([
      unwrap(api.GET("/api/profiles/{pid}/runs/latest", { params: { path: { pid }, query: { limit: 200 } } })).catch(
        (e) => {
          if (e instanceof ApiError && e.status === 404) return null;
          throw e;
        },
      ),
      unwrap(api.GET("/api/profiles/{pid}/saved", { params: { path: { pid } } })),
    ]);
    const map = new Map<string, string>();
    for (const r of run?.results ?? []) map.set(r.scholarship_key, r.name);
    for (const s of saved) map.set(s.key, (s.snapshot as { name?: string }).name ?? s.key);
    if (rawKey && !map.has(rawKey)) {
      // Opened by a link to a scholarship that is neither matched nor saved: name it from the catalog.
      const s = await api.GET("/api/scholarships/{key}", { params: { path: { key: rawKey } } });
      map.set(rawKey, s.data?.name ?? rawKey);
    }
    return map;
  }, [pid, rawKey]);

  const key = rawKey ?? [...(options.data?.keys() ?? [])][0];
  const history = useLoad(
    async (): Promise<Turn[]> =>
      key ? unwrap(api.GET("/api/profiles/{pid}/chat/{key}", { params: { path: { pid, key } } })) : [],
    [pid, key],
  );
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    // Braces matter: newer browsers return a Promise from scrollIntoView, and React would call it as a cleanup.
    end.current?.scrollIntoView({ block: "end" });
  }, [history.data, pending]);

  async function ask(e: React.FormEvent, asked?: string) {
    e.preventDefault();
    const q = (asked ?? question).trim();
    if (!q || !key) return;
    setPending(q);
    setQuestion("");
    setError("");
    input.current?.focus(); // a starter button disappears once asked: keep keyboard focus in the chat
    try {
      await unwrap(api.POST("/api/profiles/{pid}/chat/{key}", { params: { path: { pid, key } }, body: { question: q } }));
      await history.reload();
    } catch (err) {
      setError(errorText(err));
      setQuestion(q);
    } finally {
      setPending(null);
    }
  }

  useRestore(options.data !== undefined);
  if (options.error) return <div className="notice error" role="alert">{options.error}</div>;
  if (options.data && options.data.size === 0 && !rawKey) // a link to one scholarship still opens its chat
    return (
      <section>
        <div className="page-head">
          <h1>Ask the advisor</h1>
        </div>
        <div className="empty">
          <h2>No scholarships to ask about yet</h2>
          <p>Find your matches first, then pick one to ask about.</p>
          <Link className="button primary" to={`/p/${pid}/matches`}>
            Go to matches
          </Link>
        </div>
      </section>
    );

  return (
    <section className="advisor">
      <div className="page-head">
        <h1>Ask the advisor</h1>
      </div>
      {!health.llm_available && (
        <div className="notice info">
          AI chat is off (rule-based mode). Asking still works: you get what the app already knows about the award, its
          score breakdown and any Verify notes. <InfoLink faq="modes" about="AI review and rule-based mode" />
        </div>
      )}
      <label className="field">
        <span>Scholarship</span>
        <select
          value={key ?? ""}
          onChange={(e) => navigate(`/p/${pid}/advisor/${encodeURIComponent(e.target.value)}`, { replace: true })}
        >
          {[...(options.data ?? new Map<string, string>())].map(([k, name]) => (
            <option key={k} value={k}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <p className="muted small">
        Answers are grounded in the listing and your match analysis. The advisor won't guess facts that aren't in the
        listing, and it won't write your essays for you. <InfoLink faq="advisor" about="what the advisor can answer" />
      </p>

      <div className="chat" role="log" aria-label="Conversation" aria-busy={!!pending}>
        {history.data?.length === 0 && !pending && (
          <div className="chat-empty">
            Not sure where to start? Try one of these:
            <ul>
              {STARTERS.map((q) => (
                <li key={q}>
                  <button type="button" onClick={(e) => void ask(e, q)}>
                    {q}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {(history.data ?? []).map((t) => (
          <div key={t.id} className={`bubble ${t.role}`}>
            {t.content}
          </div>
        ))}
        {pending && (
          <>
            <div className="bubble user">{pending}</div>
            <div className="bubble assistant muted">Thinking…</div>
          </>
        )}
        <div ref={end} />
      </div>
      {error && <div className="notice error" role="alert">{error}</div>}
      <form onSubmit={ask} className="row chat-input">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={2000}
          placeholder="e.g. What should I do first? Which essay could I reuse?"
          aria-label="Your question"
          ref={input}
          readOnly={!!pending} // not disabled: that would drop keyboard focus while the answer loads
        />
        <button type="submit" className="primary" disabled={!!pending || !question.trim()}>
          Ask
        </button>
      </form>
    </section>
  );
}
