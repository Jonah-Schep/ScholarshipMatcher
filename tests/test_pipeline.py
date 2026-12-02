from scholarmatch import db
from scholarmatch.agents.chat import ChatAgent
from scholarmatch.agents.supervisor import Supervisor
from scholarmatch.llm import LLMError, OfflineLLM
from scholarmatch.matching import rubric
from scholarmatch.models import ScoreJudgement
from scholarmatch.run_summary import ai_reviewed_count, review_mode_label
from tests.conftest import AS_OF, FakeLLM


def keys(run):
    return [r.scholarship_key for r in run.results]


def excl(run):
    return {e.scholarship_key: e for e in run.exclusions}


def get(run, key):
    return next(r for r in run.results if r.scholarship_key == key)


def test_hard_filter_is_deterministic_and_explained(catalog, profile):
    run = Supervisor(OfflineLLM()).run(profile, AS_OF)
    assert run.mode == "heuristic"
    assert set(keys(run)) == {"test:svc", "test:women", "test:4h", "academicworks_vt:vt1", "test:open"}
    assert run.stats["sql_excluded"] == {
        "flagged as scam/spam": 1, "deadline passed": 1, "loan, reimbursement or form, not a scholarship": 1,
        "for students of a school not on your list": 1, "restricted to another state": 1,
        "GPA below stated minimum": 1}
    for r in run.results:
        assert len(r.rubric) == 5 and abs(sum(line.points for line in r.rubric) - r.match_score) < 0.11
        assert all(line.why for line in r.rubric) and 0 < r.win_probability <= 0.9


def test_same_inputs_same_output(catalog, profile):
    sup = Supervisor(OfflineLLM())
    a = sup.run(profile, AS_OF)
    assert sup.run(profile, AS_OF).run_id == a.run_id                    # identical request -> stored run
    b = sup.run(profile, AS_OF, force=True)                              # recomputed from scratch
    assert [r.model_dump() for r in a.results] == [r.model_dump() for r in b.results]
    assert sup.fingerprint(profile, AS_OF) != sup.fingerprint(profile.model_copy(update={"gpa": 3.7}), AS_OF)


def test_unknown_never_excludes(catalog, profile):
    p = profile.model_copy(update={"gender": "", "majors": [], "gpa": None})
    run = Supervisor(OfflineLLM()).run(p, AS_OF)
    assert any(f.startswith("Verify — Gender") for f in get(run, "test:women").flags)
    assert "test:gpa" in keys(run)                                       # GPA unknown -> kept and flagged
    male = Supervisor(OfflineLLM()).run(profile.model_copy(update={"gender": "male"}), AS_OF)
    assert "Gender" in excl(male)["test:women"].reason


def test_preferences(catalog, profile):
    run = Supervisor(OfflineLLM()).run(profile.model_copy(update={"no_essay_only": True, "min_award": 800}), AS_OF)
    ex = excl(run)
    assert ex["test:svc"].stage == "preference" and ex["test:open"].stage == "preference"


def test_llm_pipeline_filter_score_verify(catalog, profile):
    llm = FakeLLM()
    run = Supervisor(llm).run(profile, AS_OF)
    assert run.mode == "llm"
    assert excl(run)["test:4h"].stage == "fuzzy_filter" and "4-H club" in excl(run)["test:4h"].reason
    svc = get(run, "test:svc")
    assert svc.judgement.fit == "strong" and not any("Low confidence" in f for f in svc.flags)
    assert run.results[0].scholarship_key == "test:svc"
    # second, forced run: every agent call is a cache hit and the result is identical
    llm2 = FakeLLM()
    run2 = Supervisor(llm2).run(profile, AS_OF, force=True)
    assert llm2.usage["calls"] == 0 and llm2.usage["cache_hits"] > 0
    assert [r.model_dump() for r in run.results] == [r.model_dump() for r in run2.results]


def test_supervisor_rejects_hallucinated_evidence_then_accepts(catalog, profile):
    run = Supervisor(FakeLLM(bad_scorer_rounds=1)).run(profile, AS_OF)
    svc = get(run, "test:svc")
    assert svc.judgement.fit == "strong"
    assert all(e.student_evidence != "Student council president" for e in svc.judgement.fit_evidence)
    events = [(a["agent"], a["event"]) for a in db.audit_for(run.run_id)]
    assert ("scorer", "rejected") in events and ("scorer", "accepted") in events


def test_supervisor_fails_safe_when_retries_exhausted(catalog, profile):
    run = Supervisor(FakeLLM(bad_scorer_rounds=99)).run(profile, AS_OF)
    svc = get(run, "test:svc")
    assert svc.judgement.fit == "moderate"                               # 1 grounded match left -> downgraded
    assert any("Low confidence" in f for f in svc.flags)


def test_verifier_rejection_downgrades_fit(catalog, profile):
    run = Supervisor(FakeLLM(verifier_rejects=True)).run(profile, AS_OF)
    svc = get(run, "test:svc")
    assert svc.judgement.fit == "weak"                                   # verifier's conservative rating wins
    assert svc.judgement.fit_evidence == []                              # disputed evidence is not shown as support
    flag = next(f for f in svc.flags if f.startswith("Low confidence"))
    assert "disputed" in flag and "leadership" in flag and "weak link" in flag   # the dissent itself is shown


def test_verifier_objection_citing_text_not_in_the_sources_does_not_count(catalog, profile):
    run = Supervisor(FakeLLM(verifier_rejects=True, verifier_counter_quote="Applicants must hold elected office")).run(
        profile, AS_OF)
    svc = get(run, "test:svc")
    assert len(svc.judgement.fit_evidence) == 2                          # unsupported objections are ignored...
    assert svc.judgement.fit == "weak"                                   # ...but the rating doubt still lowers the fit
    events = [(a["agent"], a["event"]) for a in db.audit_for(run.run_id)]
    assert ("verifier", "unsubstantiated") in events


def test_drop_quoting_a_sentence_without_a_requirement_fails_open(catalog, profile):
    run = Supervisor(FakeLLM(drop_quote="4-H Alumni Scholarship")).run(profile, AS_OF)
    r = get(run, "test:4h")
    assert r.filter_verdict.verdict == "uncertain" and any(f.startswith("Check —") for f in r.flags)


def test_ungrounded_drop_fails_open(catalog, profile):
    run = Supervisor(FakeLLM(ungrounded_drop=True)).run(profile, AS_OF)
    r = get(run, "test:4h")
    assert r.filter_verdict.verdict == "uncertain" and any(f.startswith("Check —") for f in r.flags)


def test_no_pii_reaches_agents(catalog, profile):
    llm = FakeLLM(ungrounded_drop=True)                                  # keeps test:4h in the results
    profile = profile.model_copy(update={"affiliations": ["Parent works at Zyxwv Holdings", "member of 4-H club"],
                                         "age": 73})
    run = Supervisor(llm).run(profile, AS_OF)
    assert next(h for h in get(run, "test:4h").hard_checks if h.name == "Specific group").result == "pass"
    ChatAgent(llm, profile, run).ask("test:svc", "What should I do first?")
    ChatAgent(llm, profile, run).ask("test:4h", "Am I eligible?")      # the chat sees its "Specific group" check
    blob = "\n".join(llm.prompts)
    for secret in ("Jordan", "Testcase", "Montgomery", "Blacksburg", "Hispanic", "Zyxwv", "Parent works at",
                   '"affiliations"', "no_special_affiliations", "73"):
        assert secret not in blob, secret
    # Field names are checked inside the student-profile blocks: since WP7 the Filter's list of already-checked
    # *listing* rules may carry the award's own "gender" limit (here "female students majoring in engineering").
    views = [part.split("</student_profile>")[0] for part in blob.split("<student_profile>")[1:]]
    assert views
    for view in views:
        for key in ('"gender"', '"ethnicities"', '"affiliations"', '"age"', '"county"', '"city"', '"high_school"',
                    '"display_name"', '"disability"'):
            assert key not in view, key
    assert '"age"' not in blob and '"ethnicities"' not in blob
    assert "Robotics team captain" in blob
    assert "affiliations" not in profile.redacted_view() and "no_special_affiliations" not in profile.redacted_view()
    assert "age" not in profile.redacted_view()


def test_group_limited_award_kept_with_verify_unless_student_says_none_apply(catalog, profile):
    run = Supervisor(OfflineLLM()).run(profile, AS_OF)
    r = get(run, "test:4h")                                              # no affiliations listed: kept, flagged
    assert any(f.startswith("Verify — Specific group") for f in r.flags)
    assert next(h for h in r.hard_checks if h.name == "Specific group").weight == "restrictive"
    member = Supervisor(OfflineLLM()).run(profile.model_copy(update={"affiliations": ["4-H club member"]}), AS_OF)
    assert next(h for h in get(member, "test:4h").hard_checks if h.name == "Specific group").result == "pass"
    none = Supervisor(OfflineLLM()).run(profile.model_copy(update={"no_special_affiliations": True}), AS_OF)
    assert "Specific group" in excl(none)["test:4h"].reason and "test:svc" in keys(none)


def test_sorting_and_saved(catalog, profile):
    run = Supervisor(OfflineLLM()).run(profile, AS_OF)
    big = rubric.sort_results(run.results, "Largest award")
    assert big[0].scholarship_key == "test:svc" and big[-1].amount_value is None
    assert rubric.sort_results(run.results, "Easiest to apply")[0].effort_hours == min(r.effort_hours for r in run.results)
    db.save_profile(profile)
    db.save_scholarship("t1", "test:svc", run.results[0].model_dump())
    assert db.list_saved("t1")[0]["key"] == "test:svc" and db.load_profile("t1").gpa == 3.6
    db.delete_profile("t1")
    assert db.load_profile("t1") is None and db.list_saved("t1") == []


class ScorerDownLLM(FakeLLM):
    """Every Scorer call fails, as on 2026-11-10 when the endpoint returned 502 for most calls."""
    name = "fake-scorer-down"

    def _structured(self, role, system, user, schema):
        if schema is ScoreJudgement:
            raise LLMError("502 backend unavailable")
        return super()._structured(role, system, user, schema)


def test_run_header_counts_items_actually_reviewed_by_agents(catalog, profile):
    down = Supervisor(ScorerDownLLM()).run(profile, AS_OF)
    assert down.mode == "llm" and down.results
    assert all(r.mode == "heuristic" for r in down.results)
    assert ai_reviewed_count(down) == 0
    assert review_mode_label(down) == "rule-based (AI review unavailable)"
    assert all(any("AI review step failed" in f for f in r.flags) for r in down.results)


def test_run_header_labels_for_working_and_offline_runs(catalog, profile):
    ok = Supervisor(FakeLLM()).run(profile, AS_OF)
    n = len(ok.results)
    assert n and review_mode_label(ok) == f"AI-reviewed ({n} of {n})"
    partial = ok.model_copy(update={"results": [ok.results[0].model_copy(update={"mode": "heuristic"}), *ok.results[1:]]})
    assert review_mode_label(partial) == f"AI-reviewed ({n - 1} of {n})"
    assert review_mode_label(Supervisor(OfflineLLM()).run(profile, AS_OF)) == "rule-based"
    empty = ok.model_copy(update={"results": []})            # WP8: no candidates is not an AI outage
    assert review_mode_label(empty) == "AI review on (nothing passed the rule checks to review)"


def test_progress_reports_agent_stage_before_first_item_finishes(catalog, profile):
    msgs = []
    Supervisor(FakeLLM()).run(profile, AS_OF, progress=lambda msg, frac: msgs.append((msg, frac)))
    texts = [m for m, _ in msgs]
    assert texts[0].startswith("Filtering the catalog")
    assert any(t.startswith("Shortlisted") for t in texts)
    first = next(i for i, t in enumerate(texts) if t.startswith("Agents reviewing scholarships… 0/"))
    assert first < next(i for i, t in enumerate(texts) if t.startswith("Agents reviewing scholarships… 1/"))
    assert [f for _, f in msgs] == sorted(f for _, f in msgs) and texts[-1] == "Done."


def test_zero_award_amount_shows_as_unknown(profile):
    from scholarmatch.scrapers.runner import ingest
    from tests.conftest import sch
    ingest([sch("prog", "Andrew and Margaret Little Real Estate Fund", "Supports the real estate program.",
                amount_raw="$0.00", amount_min=None, amount_max=None)])
    r = get(Supervisor(OfflineLLM()).run(profile, AS_OF), "test:prog")
    assert r.amount_display == "Varies" and r.amount_value is None and r.expected_value is None
    assert rubric.ZERO_AMOUNT_FLAG in r.flags
    assert next(line for line in r.rubric if line.dimension == "Award value").rating == "varies"


def test_chat_persists_and_works_offline(catalog, profile):
    run = Supervisor(OfflineLLM()).run(profile, AS_OF)
    out = ChatAgent(OfflineLLM(), profile, run).ask("test:svc", "How hard is this?")
    assert "Competition" in out
    assert [t["role"] for t in db.chat_history("t1", "test:svc")] == ["user", "assistant"]


def test_title_only_rows_fall_in_the_pre_rank(catalog, profile):
    from scholarmatch.scrapers.runner import ingest
    from tests.conftest import sch
    ingest([sch("vt_title", "Smith Family Endowed Scholarship", "", source="academicworks_vt", school="vt",
                geo_scope="va", amount_raw="Varies", amount_min=None, amount_max=None,
                extra={"detail_fetched": False})])
    run = Supervisor(OfflineLLM()).run(profile, AS_OF)
    title = get(run, "academicworks_vt:vt_title")
    cert = next(line for line in title.rubric if line.dimension == "Eligibility certainty")
    assert cert.rating == "30%" and "no eligibility details" in cert.why
    assert any("Only the listing title" in f for f in title.flags)
    assert keys(run).index("academicworks_vt:vt_title") > keys(run).index("test:svc")
    assert keys(run).index("academicworks_vt:vt_title") > keys(run).index("academicworks_vt:vt1")


# ----------------------------------------------------------------------------- WP7: Extractor merge with the rules
def _llm_criteria(llm, s):
    from scholarmatch.ingest import extract_rules
    rules = extract_rules.extract(s)
    return Supervisor(llm)._llm_criteria(s, "hash-" + s.source_id, rules), rules


def test_ungrounded_restricted_group_falls_back_to_rule_value(catalog):
    from tests.conftest import CATALOG
    four_h = next(s for s in CATALOG if s.source_id == "4h")
    llm = FakeLLM(extract={"4-H": {"restricted_groups": ["children of Zeta Corp employees"],
                                   "quotes": {"restricted_groups": "For children of Zeta Corp employees"}}})
    c, rules = _llm_criteria(llm, four_h)
    assert c.restricted_groups == rules.restricted_groups == ["current members of a 4-H club"]
    assert c.evidence["restricted_groups"] == rules.evidence["restricted_groups"]
    assert any(n.startswith("restricted_groups: AI extraction had no supporting quote") for n in c.notes)
    assert "restricted_groups" in c.from_rules
    rejected = [a for a in db.audit_for("") if a["event"] == "rejected"]
    assert rejected and "restricted_groups" in str(rejected[0]["detail"])


def test_grounded_llm_only_restricted_group_gives_restrictive_unknown(profile):
    from scholarmatch.scrapers.runner import ingest
    from tests.conftest import sch
    ingest([sch("mill", "Mill Families Award", "For families who work at the Qwerty Mills plant.")])
    offline = Supervisor(OfflineLLM()).run(profile, AS_OF)
    assert not any(h.name == "Specific group" for h in get(offline, "test:mill").hard_checks)   # rules miss it
    llm = FakeLLM(extract={"Qwerty Mills": {
        "restricted_groups": ["families who work at the Qwerty Mills plant"],
        "quotes": {"restricted_groups": "families who work at the Qwerty Mills plant"}}})
    r = get(Supervisor(llm).run(profile, AS_OF), "test:mill")
    assert r.mode == "llm"
    group = next(h for h in r.hard_checks if h.name == "Specific group")
    assert group.result == "unknown" and group.weight == "restrictive"
    assert any(f.startswith("Verify — Specific group") for f in r.flags)


def test_rule_locality_survives_when_extractor_returns_none(profile):
    from scholarmatch.matching import hard_filter
    from scholarmatch.scrapers.runner import ingest
    from tests.conftest import sch
    watson = sch("watson", "Watson Scholarship", "Open to students from Northampton or Accomack counties.")
    ingest([watson])
    c, rules = _llm_criteria(FakeLLM(), watson)                         # the scripted Extractor gives no localities
    assert c.extracted_by == "llm+rules" and c.localities == ["Northampton County", "Accomack County"]
    assert c.evidence["localities"] == rules.evidence["localities"] and "localities" in c.from_rules

    def locality(county):
        p = profile.model_copy(update={"county": county})
        return next(h for h in hard_filter.check(watson, c, p) if h.name == "Locality").result

    assert locality("Montgomery") == "fail" and locality("Northampton") == "pass"
    run = Supervisor(FakeLLM()).run(profile.model_copy(update={"county": "Northampton"}), AS_OF)
    r = get(run, "test:watson")
    assert r.mode == "llm" and next(h for h in r.hard_checks if h.name == "Locality").result == "pass"


class ScorerBugLLM(FakeLLM):
    def _structured(self, role, system, user, schema):
        if schema is ScoreJudgement:
            raise KeyError("unexpected bug")
        return super()._structured(role, system, user, schema)


def test_unexpected_error_in_one_item_does_not_end_the_run(catalog, profile):
    """WP8: in the live app an error escaped one item and replaced the whole page with a traceback."""
    run = Supervisor(ScorerBugLLM()).run(profile, AS_OF)
    assert run.results and all(r.mode == "heuristic" for r in run.results)
    assert all(any("AI review step failed" in f for f in r.flags) for r in run.results)


def test_eval_agents_compares_rules_single_agent_and_pipeline(tmp_path, capsys):
    """scripts/eval_agents.py runs all three modes on the regression corpus and reports the comparison."""
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import eval_agents
    out = tmp_path / "eval.json"
    assert eval_agents.main(["--profiles", "maya,sam", "--json", str(out)], llm=FakeLLM()) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert set(data) == {"rules", "single", "pipeline"}
    assert data["rules"]["usage"]["calls"] == 0
    assert data["pipeline"]["usage"]["calls"] > data["single"]["usage"]["calls"] > 0
    assert set(data["pipeline"]["profiles"]) == {"maya", "sam"}
    text = capsys.readouterr().out
    assert "inel_top10" in text and "pipeline:" in text


def test_items_below_the_review_cap_stay_in_the_results(catalog, profile, monkeypatch):
    """pipeline-2: the AI-review cap limits agent calls, never what the student sees."""
    from scholarmatch import config
    monkeypatch.setattr(config, "MAX_LLM_CANDIDATES", 2)
    llm = FakeLLM()
    run = Supervisor(llm).run(profile, AS_OF)
    uncapped = Supervisor(OfflineLLM()).run(profile, AS_OF)
    below = [r for r in run.results if r.below_cap]
    assert run.stats["reviewed"] == 2 and run.stats["below_cap"] == len(below) == run.stats["eligible"] - 2
    assert below and all(r.mode == "heuristic" for r in below)
    assert not any(e.stage == "cap" for e in run.exclusions)
    # every scholarship the rules let through is either reviewed or listed below the cap: nothing is cut
    assert {r.scholarship_key for r in run.results} | {e.scholarship_key for e in run.exclusions
                                                       if e.stage in ("fuzzy_filter", "hard_filter")} >= set(keys(uncapped))
    # agents never saw the listings below the cap
    for r in below:
        assert not any(r.name in prompt for prompt in llm.prompts)
    # reviewed items come first in every sort order
    for order in rubric.SORTS:
        flags = [r.below_cap for r in rubric.sort_results(run.results, order)]
        assert flags == sorted(flags), order


def test_rule_based_mode_is_not_capped(catalog, profile, monkeypatch):
    from scholarmatch import config
    full = Supervisor(OfflineLLM()).run(profile, AS_OF)
    monkeypatch.setattr(config, "MAX_LLM_CANDIDATES", 1)
    capped = Supervisor(OfflineLLM()).run(profile, AS_OF, force=True)
    assert keys(capped) == keys(full) and not any(r.below_cap for r in capped.results)


def test_pipeline_version_is_in_the_fingerprint(catalog, profile, monkeypatch):
    from scholarmatch import config
    sup = Supervisor(OfflineLLM())
    before = sup.fingerprint(profile, AS_OF)
    monkeypatch.setattr(config, "PIPELINE_VERSION", "pipeline-x")
    assert sup.fingerprint(profile, AS_OF) != before
