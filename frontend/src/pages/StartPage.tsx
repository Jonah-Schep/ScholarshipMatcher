import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { PROFILE_ID, useApp } from "../Layout";

export function StartPage() {
  const { profiles } = useApp();
  const navigate = useNavigate();
  const [newId, setNewId] = useState("");

  function createProfile(e: React.FormEvent) {
    e.preventDefault();
    const id = newId.trim().toLowerCase();
    if (!PROFILE_ID.test(id)) return;
    setNewId("");
    navigate(`/p/${id}/profile`);
  }

  return (
    <section className="stack">
      <div className="hero">
        <div className="hero-title">
          <h1>Scholarships you can actually win</h1>
        </div>
        <p className="hero-lede">
          For students in Virginia, North Carolina and South Carolina. Rules check every listing first, then AI reviewers
          explain each real match. Your profile stays on this computer.
        </p>
      </div>

      <div className="welcome">
        <div className="panel">
          <h2>Your profiles</h2>
          {profiles.length ? (
            <div className="profile-list">
              {profiles.map((p) => (
                <Link key={p} to={`/p/${p}/matches`}>
                  <span>{p}</span>
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
                    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M5 12h14M13 6l6 6-6 6" />
                  </svg>
                </Link>
              ))}
            </div>
          ) : (
            <p className="muted">No profiles yet. Create one to get started.</p>
          )}
        </div>

        <form onSubmit={createProfile} className="panel stack">
          <h2 style={{ margin: 0 }}>New profile</h2>
          <label className="field">
            <span>Profile name (letters, numbers, - or _)</span>
            <input
              value={newId}
              onChange={(e) => setNewId(e.target.value.toLowerCase().replace(/[^a-z0-9_-]/g, ""))}
              placeholder="e.g. jonah"
              maxLength={40}
            />
          </label>
          <button type="submit" className="primary" disabled={!PROFILE_ID.test(newId)}>
            Create profile
          </button>
        </form>
      </div>

      <p className="muted small">
        Showing ScholarMatch to someone? {/* a full page load: demo mode is set up before the app starts */}
        <a href="/demo">Open the demo</a> or <a href="/demo/play">play it by itself</a>: a sample student and a recorded
        run, so nothing has to wait for the AI. Your own profiles are untouched.
      </p>
    </section>
  );
}
