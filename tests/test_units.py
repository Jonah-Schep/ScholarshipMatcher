from pathlib import Path

from scholarmatch.ingest import extract_rules, scam
from scholarmatch.scrapers import academicworks as aw
from scholarmatch.scrapers import gsites, state_aid
from scholarmatch.scrapers.pending import classify_geo_scope
from scholarmatch.textutil import is_grounded, is_zero_amount, parse_amounts, parse_date, redact_pii
from tests.conftest import sch

FIX = Path(__file__).parent / "fixtures"


def rd(name):
    return (FIX / name).read_text(encoding="utf-8")


def test_grounding_gate():
    src = "Applicants must have a minimum GPA of 3.0 and live in “Wake County”."
    assert is_grounded("minimum gpa  of 3.0", src)
    assert is_grounded('live in "Wake County"', src)
    assert not is_grounded("minimum GPA of 3.5", src)
    assert not is_grounded("GPA", src)            # too short to count as evidence


def test_amounts_and_dates():
    assert parse_amounts("$3,000 per year for 4 years") == (3000, 3000)
    assert parse_amounts("$500-$5,000") == (500, 5000)
    assert parse_amounts("Varies") == (None, None)
    assert parse_amounts("$80 per credit hour") == (None, None)
    assert parse_date("11/16/2026") == "2026-11-16"
    assert parse_date("March 1, 2027") == "2027-03-01"
    assert parse_date("Feb. 6") is None           # no year -> do not guess
    assert parse_date("Ended") is None


def test_zero_amount_is_unknown_not_zero():
    from scholarmatch.matching import rubric
    assert parse_amounts("$0.00") == (None, None)
    assert parse_amounts("$0 - $0") == (None, None)
    assert is_zero_amount("$0.00") and is_zero_amount("$0 - $0")
    assert not is_zero_amount("$0 - $1,000") and not is_zero_amount("Varies") and not is_zero_amount("")
    zero = sch("z", "Program Fund", "Supports the program.", amount_raw="$0.00", amount_min=0, amount_max=0)
    assert rubric.amount_value(zero) is None and rubric.amount_display(zero) == "Varies"
    assert rubric.amount_display(sch("v", "V", "x", amount_raw="")) == "Varies"
    real = sch("r", "Real", "x", amount_raw="$500-$5,000", amount_min=500, amount_max=5000)
    assert rubric.amount_value(real) == 2750 and rubric.amount_display(real) == "$500-$5,000"


def test_redaction():
    out = redact_pii("I am Jordan Testcase, jt@example.com, 540-555-1212.", ("Jordan Testcase",))
    assert "Jordan" not in out and "example.com" not in out and "555" not in out


def test_academicworks_parsers():
    rows = aw.parse_listing(rd("aw_listing.html"))
    assert len(rows) == 50 and rows[0]["id"].isdigit() and rows[0]["name"]
    s = aw.to_scholarship("vt", rows[0], aw.parse_detail(rd("aw_detail.html")))
    assert s.source == "academicworks_vt" and s.school == "vt" and s.description
    assert len(s.extra["supplemental_questions"]) == 3
    c = extract_rules.extract(s)
    assert c.requirements.essay_count == 3 and c.application_method == "direct" and c.need_based


def test_sc_che_parser():
    rows, problems = state_aid.parse_che(rd("sc_che.html"))
    assert not problems and len(rows) == 9
    by = {r.name: r for r in rows}
    assert by["Free Tuition for Residents Over 60"].extra["aid_type"] == "waiver"
    assert all(r.geo_scope == "sc" for r in rows)
    assert extract_rules.extract(rows[0]).residency_states == ["SC"]


def test_gsites_parser_flags_stale_rows():
    rows = gsites.parse_page("qc", "https://sites.google.com/x", rd("gsite_qc2c.html"))
    assert len(rows) >= 10
    assert all(r.raw_text and r.region == "charlotte" for r in rows)
    assert all(r.status == "ended" for r in rows if r.extra.get("stale"))     # 2022 list: kept, never shown as open
    assert not any(r.name.startswith("http") for r in rows)
    a, b = rows[0].model_copy(), rows[0].model_copy(update={"sources": ["https://other"]})
    merged = gsites.dedupe([a, b])
    assert len(merged) == 1 and len(merged[0].sources) == 2


def test_scam_screen():
    assert scam.screen(sch("a", "X", "A $5 processing fee applies. Winners are selected at random."))[0] == "block"
    assert scam.screen(sch("b", "X", "There is no application fee. Essay required."))[0] == "ok"
    assert scam.screen(sch("c", "Lottery Tuition Assistance", "Funded by the SC Education Lottery.", source="sc_che"))[0] == "ok"
    assert scam.screen(sch("d", "X", "Sponsored by BigWin Casino."))[0] == "block"
    # trusted source: flag, never hide
    assert scam.screen(sch("e", "X", "Sponsored by BigWin Casino.", source="academicworks_vt"))[0] == "warn"


def test_rules_preference_is_soft_not_hard():
    c = extract_rules.extract(sch(
        "w", "Women in Engineering Scholarship",
        "Awarded to female students majoring in engineering. Preference given to residents of Roanoke County."))
    assert c.gender == "female" and "engineering" in c.majors
    assert c.localities == [] and c.residency_states == [] and any("Roanoke" in x for x in c.soft_criteria)
    c2 = extract_rules.extract(sch("g", "G", "Applicants must have a minimum GPA of 3.25. Open to residents of Virginia."))
    assert c2.min_gpa == 3.25 and c2.residency_states == ["VA"] and "min_gpa" in c2.evidence


def test_cos_geo_scope_rule():
    assert classify_geo_scope([], []) == ("national", [])
    assert classify_geo_scope(["NC"], []) == ("nc", ["NC"])
    assert classify_geo_scope(["NC", "SC", "GA"], []) == ("multi_state", ["NC", "SC"])
    assert classify_geo_scope(["TX"], ["TX"]) == ("other_state", [])


def test_field_match_uses_specific_fields_not_groups():
    fm = extract_rules.field_match
    assert fm(["engineering"], ["Mechanical Engineering"]) == "pass"           # broad award, specific student
    assert fm(["mechanical engineering"], ["Mechanical Engineering"]) == "pass"
    assert fm(["Computer Engineering", "Computer Science"], ["Mechanical Engineering"]) == "fail"
    assert fm(["Dental Medicine"], ["Nursing"]) == "fail"                     # same "health" group, other field
    assert fm(["Physician Assistant Studies"], ["Nursing"]) == "fail"
    assert fm(["health sciences"], ["Nursing"]) == "pass"
    assert fm(["Clinical Nurse Specialist"], ["Nursing"]) == "unknown"        # student gave only the broad field
    assert fm(["mechanical engineering"], ["Engineering"]) == "unknown"
    assert fm(["Fashion Merchandising"], ["Nursing"]) == "fail"
    assert fm(["Underwater basket weaving"], ["Nursing"]) == "unknown"         # unmapped -> never a fail
    # A sentence naming a sub-field does not also count as the broad field.
    assert extract_rules.field_keys("majoring in Computer Engineering or Computer Science") == {
        "computer engineering", "computer science"}


def test_hard_filter_major_and_level_checks():
    from scholarmatch.matching import hard_filter
    from scholarmatch.models import StudentProfile
    nurse = StudentProfile(profile_id="n", state="NC", level="hs_senior", intended_schools=["ecu"], majors=["Nursing"])
    dental = sch("d", "Griffin Endowed", "This School of Dental Medicine scholarship is for students enrolled in "
                 "the dental medicine program with demonstrated financial need.",
                 source="academicworks_ecu", school="ecu", geo_scope="nc")
    res = {h.name: h.result for h in hard_filter.check(dental, extract_rules.extract(dental), nurse)}
    assert res["Field of study"] == "fail"

    coop = sch("w", "Kimberly Ware Award", "Recognizes an outstanding graduating senior who completed one or more "
               "work terms through the Cooperative Education and Internship Program.",
               source="academicworks_vt", school="vt", geo_scope="va")
    c = extract_rules.extract(coop)
    assert "hs_senior" not in c.levels and "undergrad" in c.levels and "senior" in c.class_years
    hs = StudentProfile(profile_id="h", state="VA", level="hs_senior", intended_schools=["vt"])
    res = {h.name: h.result for h in hard_filter.check(coop, c, hs)}
    assert res["Education level"] == "fail"

    # On a high-school counselor page "graduating senior" still means a high-school senior.
    hs_page = sch("g", "Local Award", "Graduating senior of a North Carolina high school.", source="gsite_test")
    assert "hs_senior" in extract_rules.extract(hs_page).levels


def test_check_names_are_readable():
    from scholarmatch.matching import hard_filter
    from scholarmatch.models import StudentProfile
    s = sch("c", "Citizens Award", "Applicants must be a U.S. citizen or permanent resident.")
    c = extract_rules.extract(s)
    c.us_citizen_or_resident_required = True
    names = [h.name for h in hard_filter.check(s, c, StudentProfile(profile_id="x", state="VA"))]
    assert "Citizenship" in names and "U" not in names


def test_rule_majors_keep_the_specific_field():
    s = sch("wil", "Wilson Scholarship", "Awarded to an undergraduate student majoring in Computer Engineering, "
            "Computer Information Systems, or Computer Science. Supports students in the College of Engineering.")
    c = extract_rules.extract(s)
    assert "engineering" not in c.majors and "computer engineering" in c.majors
    assert extract_rules.field_match(c.majors, ["Mechanical Engineering"]) == "fail"
    cns = sch("cns", "CNS Award", "The scholarship is intended for students enrolled in the Clinical Nurse "
              "Specialists programs within the College of Nursing.")
    assert extract_rules.field_match(extract_rules.extract(cns).majors, ["Nursing"]) == "unknown"


# ----------------------------------------------------------------------------- WP2: certainty when info is missing
def _rubric_bits():
    from scholarmatch.matching import rubric
    from scholarmatch.models import Criteria, HardCheck, ScoreJudgement, StudentProfile
    j = ScoreJudgement(fit="moderate", fit_evidence=[], essay_reuse="not_applicable", reusable_essay_title="",
                       strengths=[], gaps=[], summary="Eligibility-based award.")
    p = StudentProfile(profile_id="u", state="VA", level="undergrad", current_school="vt", gpa=3.5,
                       majors=["Nursing"])
    return rubric, Criteria, HardCheck, j, p


def _certainty(r):
    return next(line for line in r.rubric if line.dimension == "Eligibility certainty")


def test_title_only_row_is_not_certain():
    rubric, Criteria, HardCheck, j, p = _rubric_bits()
    s = sch("t", "Smith Family Endowed Scholarship", "", source="academicworks_vt", school="vt", geo_scope="va",
            extra={"detail_fetched": False})
    c = extract_rules.extract(s)
    assert rubric.info_level(s, c) == "none"
    checks = [HardCheck(name="Enrollment", result="pass", detail="You attend Virginia Tech.")]
    line = _certainty(rubric.build_result(s, c, p, checks, j, "heuristic"))
    assert line.rating == "30%" and line.points == 7.5            # was 100% (Enrollment 1 of 1) before rubric-3
    assert "no eligibility details" in line.why
    # a few words of text with no detail_fetched flag is also "none"
    short = sch("t2", "Smith Fund", "Supports students.")
    assert rubric.info_level(short, extract_rules.extract(short)) == "none"


def test_thin_row_is_capped_at_sixty_percent():
    rubric, Criteria, HardCheck, j, p = _rubric_bits()
    s = sch("t", "Generous Donor Scholarship", "This fund was established in 1987 by a grateful alumnus to "
            "honor his parents, who believed deeply in the value of an education.")
    c = extract_rules.extract(s)
    assert rubric.info_level(s, c) == "thin"
    line = _certainty(rubric.build_result(s, c, p, [], j, "heuristic"))
    assert line.rating == "60%" and "no specific eligibility requirements" in line.why
    # Enrollment is a property of the source, so it does not lift a thin listing either
    vt = s.model_copy(update={"source": "academicworks_vt", "school": "vt"})
    enr = [HardCheck(name="Enrollment", result="pass", detail="You attend Virginia Tech.")]
    assert _certainty(rubric.build_result(vt, c, p, enr, j, "heuristic")).rating == "60%"


def test_row_with_real_requirements_keeps_the_ratio():
    rubric, Criteria, HardCheck, j, p = _rubric_bits()
    s = sch("t", "Nursing Merit Scholarship", "Open to undergraduate nursing majors with a minimum GPA of 3.0.")
    c = extract_rules.extract(s)
    assert rubric.info_level(s, c) == "ok"
    passes = [HardCheck(name="GPA", result="pass", detail="ok"), HardCheck(name="Field of study", result="pass", detail="ok")]
    assert _certainty(rubric.build_result(s, c, p, passes, j, "heuristic")).rating == "100%"
    mixed = [HardCheck(name="Enrollment", result="pass", detail="ok"), HardCheck(name="GPA", result="pass", detail="ok"),
             HardCheck(name="Field of study", result="unknown", detail="check")]
    assert _certainty(rubric.build_result(s, c, p, mixed, j, "heuristic")).rating == "75%"   # Enrollment not counted


def test_restrictive_unknown_counts_zero_and_cuts_chance():
    rubric, Criteria, HardCheck, j, p = _rubric_bits()
    s = sch("t", "Nursing Merit Scholarship", "Open to undergraduate nursing majors with a minimum GPA of 3.0.")
    c = extract_rules.extract(s)
    assert HardCheck(name="x", result="unknown", detail="").weight == "normal"
    normal = [HardCheck(name="GPA", result="pass", detail="ok"),
              HardCheck(name="Specific group", result="unknown", detail="Only for members.")]
    restrictive = [normal[0], normal[1].model_copy(update={"weight": "restrictive"})]
    a = rubric.build_result(s, c, p, normal, j, "heuristic")
    b = rubric.build_result(s, c, p, restrictive, j, "heuristic")
    # rubric-6: an unconfirmed group limit is capped like a listing with no details (30%), not the 50% ratio
    assert _certainty(a).rating == "75%" and _certainty(b).rating == "30%"
    assert "specific group" in _certainty(b).why
    # chance: certainty effect (0.65 vs 0.875) times the 0.25 restrictive factor
    expected = a.win_probability * (0.5 + 0.5 * 0.3) / (0.5 + 0.5 * 0.75) * rubric.RESTRICTIVE_CHANCE_FACTOR
    assert abs(b.win_probability - max(0.005, expected)) <= 0.002
    assert b.match_score < a.match_score
    assert any(f.startswith("Verify — Specific group") for f in b.flags)


def test_info_level_tolerates_fields_added_by_later_work_packages():
    from types import SimpleNamespace
    from scholarmatch.matching import rubric
    s = sch("t", "Employee Family Scholarship", "For the children of employees of Example Manufacturing Company.")
    assert "restricted_groups" in rubric.HARD_CRITERIA_FIELDS
    assert rubric.info_level(s, SimpleNamespace(restricted_groups=["children of employees"])) == "ok"
    assert rubric.info_level(s, SimpleNamespace()) == "thin"


def test_title_only_row_ranks_below_confirmed_requirements():
    rubric, Criteria, HardCheck, j, p = _rubric_bits()
    title = sch("a", "Smith Family Endowed Scholarship", "", source="academicworks_vt", school="vt", geo_scope="va",
                extra={"detail_fetched": False})
    real = sch("b", "Nursing Merit Scholarship", "Open to nursing majors with a minimum GPA of 3.0.",
               source="academicworks_vt", school="vt", geo_scope="va")
    enr = HardCheck(name="Enrollment", result="pass", detail="ok")
    r_title = rubric.build_result(title, extract_rules.extract(title), p, [enr], j, "heuristic")
    r_real = rubric.build_result(real, extract_rules.extract(real), p,
                                 [enr, HardCheck(name="GPA", result="pass", detail="ok"),
                                  HardCheck(name="Field of study", result="pass", detail="ok")], j, "heuristic")
    assert r_real.match_score > r_title.match_score and r_real.win_probability > r_title.win_probability
    for order in ("Best overall match", "Highest chance of winning"):
        assert rubric.sort_results([r_title, r_real], order)[0].scholarship_key == r_real.scholarship_key


# ----------------------------------------------------------------------------- WP3: specific groups
def _groups(text):
    return extract_rules.extract(sch("g", "Example Scholarship", text)).restricted_groups


def test_group_patterns_positive():
    cases = {   # at least one per pattern family in docs/fix_plan.md (WP3)
        "For children of employees of McGuireWoods LLP.": "children of employees of McGuireWoods LLP",
        "For sons and daughters of Acme Corp employees.": "sons and daughters of Acme Corp employees",
        "For children of tobacco growers in Southside Virginia.": "children of tobacco growers in Southside Virginia",
        "For documented descendants of Martin Luther and Clara B. Vaughan.":
            "documented descendants of Martin Luther and Clara B. Vaughan",
        "Must be a member of Phi Theta Kappa.": "member of Phi Theta Kappa",
        "Applicants must be active USATT members and must join the table tennis team.": "active USATT members",
        "Open to members in good standing of the Elks Lodge.": "members in good standing of the Elks Lodge",
        "For students receiving a Virginia tribal scholarship.": "receiving a Virginia tribal scholarship",
        "Open to recipients of the Gates Millennium Scholarship.": "recipients of the Gates Millennium Scholarship",
        "For seniors who have completed a co-op.": "completed a co-op",
        "For students registered with Services for Students with Disabilities.":
            "registered with Services for Students with Disabilities",
        "For students transferring from the Virginia Community College System (VCCS) who have earned an associate "
        "degree.": "transferring from the Virginia Community College System (VCCS)",
        "For students with diabetes or an autoimmune disease.": "students with diabetes or an autoimmune disease",
    }
    for text, phrase in cases.items():
        assert phrase in _groups(text), (text, _groups(text))
    assert _groups("For students who have earned an associate degree from any accredited school.") == [
        "earned an associate degree from any accredited school"]


def test_group_patterns_negative():
    for text in ("Preference given to children of employees of Acme Corp.",        # preference stays soft
                 "Priority will be given to members of the Elks Lodge.",
                 "Applicants should be active members of the community.",
                 "Open to any member of the graduating class.",
                 "Recipients of this scholarship will be notified in May.",
                 "Recipients of the scholarship will be announced in April.",
                 "Students receiving a scholarship must keep a 3.0 GPA.",
                 "Open to students with a disability.",
                 "Open to transfer students.",
                 "Transfer students from any college may apply.",
                 "Children of employees of the foundation are not eligible.",
                 "Must be enrolled in the College of Engineering.",
                 "Students majoring in Child Development are eligible."):
        assert _groups(text) == [], (text, _groups(text))
    s = sch("g", "Example Scholarship", "Preference given to children of employees of Acme Corp.")
    c = extract_rules.extract(s)
    assert c.restricted_groups == [] and any("children of employees" in x for x in c.soft_criteria)
    # "Recipients of the <this award> Scholarship must ..." is a renewal rule, not a group limit
    own = sch("g", "Smith Family Scholarship", "Each year, recipients of the Smith Family Scholarship must reapply.")
    assert extract_rules.extract(own).restricted_groups == []
    # "students with a disability" stays its own field
    dis = extract_rules.extract(sch("g", "Example Scholarship", "Open to students with a documented disability."))
    assert dis.disability_required and dis.restricted_groups == []


def test_group_evidence_is_grounded():
    s = sch("g", "Example Scholarship", "For dependents of Smithfield Foods employees. Minimum GPA of 3.0.")
    c = extract_rules.extract(s)
    assert c.restricted_groups == ["dependents of Smithfield Foods employees"]
    assert is_grounded(c.evidence["restricted_groups"], s.full_text())


def test_specific_group_check():
    from scholarmatch.matching import hard_filter
    from scholarmatch.models import StudentProfile
    s = sch("g", "McGuireWoods LLP Scholarship", "For children of employees of McGuireWoods LLP.")
    c = extract_rules.extract(s)

    def grp(sch_=s, c_=c, **kw):
        return next(h for h in hard_filter.check(sch_, c_, StudentProfile(profile_id="x", **kw))
                    if h.name == "Specific group")

    silent = grp()
    assert silent.result == "unknown" and silent.weight == "restrictive"
    assert "Add this under Affiliations" in silent.detail
    hit = grp(affiliations=["Mom is a paralegal at McGuireWoods"])
    assert hit.result == "pass" and "paralegal" not in hit.detail      # never echo the affiliation text
    assert grp(affiliations=["USATT member"]).result == "unknown"       # no overlap, box not ticked
    assert grp(no_special_affiliations=True).result == "fail"
    assert grp(affiliations=["USATT member"], no_special_affiliations=True).result == "fail"
    assert grp(affiliations=["McGuireWoods"], no_special_affiliations=True).result == "pass"
    # generic words and state names are not an overlap
    leaf = sch("l", "Universal Leaf Scholarship", "For children of tobacco growers in Southside Virginia.")
    lc = extract_rules.extract(leaf)
    assert grp(leaf, lc, affiliations=["Parent is a Virginia Tech employee"]).result == "unknown"
    assert grp(leaf, lc, affiliations=["family tobacco farm"]).result == "pass"


def test_group_limited_award_ranks_below_and_narrows():
    from scholarmatch.matching import hard_filter
    from scholarmatch.models import StudentProfile
    rubric, Criteria, HardCheck, j, p = _rubric_bits()
    group = sch("g", "Smithfield Foundation Scholarship", "For dependents of Smithfield Foods employees. Minimum GPA of 3.0.")
    open_ = sch("o", "Open Merit Scholarship", "Open to all students with a minimum GPA of 3.0.")
    student = StudentProfile(profile_id="x", gpa=3.5)
    rs = []
    for x in (group, open_):
        c = extract_rules.extract(x)
        rs.append(rubric.build_result(x, c, student, hard_filter.check(x, c, student), j, "heuristic"))
    assert "limited to a specific group" in rubric.narrowing(extract_rules.extract(group))
    assert any(f.startswith("Verify — Specific group") for f in rs[0].flags)
    assert rs[1].match_score > rs[0].match_score and rs[1].win_probability > rs[0].win_probability


def test_to_criteria_carries_restricted_groups_from_rules():
    from scholarmatch.agents.workers import to_criteria
    from tests.conftest import empty_extraction
    rules = extract_rules.extract(sch("g", "Example Scholarship", "For children of employees of Acme Corp."))
    x = empty_extraction()
    c = to_criteria(x, rules, "")
    assert c.restricted_groups == ["children of employees of Acme Corp"]
    assert c.evidence["restricted_groups"] == rules.evidence["restricted_groups"]


# ----------------------------------------------------------------------------- WP4: locality, college, out-of-state
def _ex(text, **kw):
    return extract_rules.extract(sch("l", "Example Scholarship", text, **kw))


def test_locality_patterns_positive():
    cases = {
        "For students from Northampton or Accomack counties.": ["Northampton County", "Accomack County"],
        "Open to residents of Mecklenburg, Union and Gaston Counties.":
            ["Mecklenburg County", "Union County", "Gaston County"],
        "Open to residents of the counties of Northampton and Accomack.": ["Northampton County", "Accomack County"],
        "For students from Smyth County in the College of Liberal Arts and Human Sciences.": ["Smyth County"],
        "Smyth County residents are eligible.": ["Smyth County"],
        "For graduates of a Pitt County high school.": ["Pitt County"],
        "Must attend a high school in Mecklenburg County": ["Mecklenburg County"],
        "Resident of Mecklenburg, Union, Iredell Counties in NC or York County, SC":
            ["Mecklenburg County", "Union County", "Iredell County", "York County"],
        "Open to residents of the City of Chesapeake.": ["City of Chesapeake"],
        "Applicants must have graduated from the Chesapeake Public School system and be college seniors.":
            ["Chesapeake Public Schools"],
        "For CMS seniors.": ["Charlotte-Mecklenburg Schools"],
        "Every senior at West Charlotte High School enrolling at Central Piedmont Community College is eligible.":
            ["West Charlotte High School"],
        "For graduates of Radford High School or high schools in Montgomery County.":
            ["Montgomery County", "Radford High School"],
    }
    for text, locs in cases.items():
        assert _ex(text).localities == locs, (text, _ex(text).localities)


def test_locality_patterns_negative():
    for text in ("Preference given to residents of Roanoke County.",            # preference stays soft
                 "Priority is given to graduates of Radford High School.",
                 "Born in Smyth County, Margaret Skelton established this scholarship for students in CLAHS.",
                 "Born in Smyth County and a graduate of Marion High School, she created this fund for students.",
                 "He graduated from Marion High School in 1950.",
                 "The Skeltons were residents of Smyth County for forty years.",
                 "Administered by the Smyth County Community Foundation, 123 Main Street, Marion.",
                 "Residents of Fairfax County are not eligible.",
                 "Charlotte County Scholarship"):
        assert _ex(text).localities == [], (text, _ex(text).localities)
    c = _ex("Open to students majoring in nursing. Preference given to residents of Roanoke County.")
    assert c.localities == [] and any("Roanoke" in x for x in c.soft_criteria)


def test_locality_evidence_is_grounded():
    s = sch("l", "Watson Scholarship", "For students from Northampton or Accomack counties. Minimum GPA of 3.0.")
    c = extract_rules.extract(s)
    assert is_grounded(c.evidence["localities"], s.full_text())


def _check(s, name, **kw):
    from scholarmatch.matching import hard_filter
    from scholarmatch.models import StudentProfile
    c = extract_rules.extract(s)
    return next((h for h in hard_filter.check(s, c, StudentProfile(profile_id="x", **kw)) if h.name == name), None)


def test_locality_check():
    watson = sch("w", "Watson Scholarship", "For students from Northampton or Accomack counties.")
    assert _check(watson, "Locality", county="Accomack").result == "pass"          # the named county passes
    assert _check(watson, "Locality", county="Northampton County").result == "pass"
    assert _check(watson, "Locality", county="Henrico").result == "fail"
    assert _check(watson, "Locality").result == "unknown"                          # nothing given
    assert _check(watson, "Locality", city="Onley").result == "unknown"           # a city does not name a county
    smyth = sch("s", "Skelton Scholarship", "For students from Smyth County.")
    assert _check(smyth, "Locality", county="Smythe").result == "fail"             # whole words only
    assert _check(smyth, "Locality", county="Smyth").result == "pass"
    gilbert = sch("g", "Gilbert Scholarship", "Applicants must have graduated from the Chesapeake Public School system.")
    assert _check(gilbert, "Locality", city="Chesapeake").result == "pass"
    assert _check(gilbert, "Locality", county="Chesapeake").result == "pass"       # independent city as county
    assert _check(gilbert, "Locality", county="Henrico").result == "fail"
    assert _check(gilbert, "Locality", high_school="Hickory High School").result == "unknown"
    moss = sch("m", "Moss Scholarship", "For graduates of Radford High School or high schools in Montgomery County.")
    assert _check(moss, "Locality", high_school="Radford High School").result == "pass"
    assert _check(moss, "Locality", county="Montgomery").result == "pass"
    assert _check(moss, "Locality", county="Loudoun").result == "fail"
    fox = sch("f", "Fox Scholarship", "Every senior at West Charlotte High School is eligible.")
    assert _check(fox, "Locality", high_school="West Charlotte High").result == "pass"
    assert _check(fox, "Locality", high_school="Myers Park High School").result == "fail"
    assert _check(fox, "Locality", city="Charlotte", county="Mecklenburg").result == "unknown"   # may be theirs
    assert _check(fox, "Locality", county="Pitt").result == "fail"
    cms = sch("c", "CMS Scholarship", "For CMS seniors.")
    assert _check(cms, "Locality", city="Charlotte").result == "pass"
    hit = _check(watson, "Locality", county="Accomack", city="Onancock", high_school="Nandua High School")
    assert not any(x in hit.detail for x in ("Onancock", "Nandua"))               # never echo the student's location


def test_destination_college():
    fox = sch("f", "Anthony Fox Scholarship",
              "Every senior at West Charlotte High School enrolling at Central Piedmont Community College is eligible.")
    assert extract_rules.extract(fox).destination_schools == ["Central Piedmont Community College"]
    assert _check(fox, "College attending").result == "unknown"
    assert _check(fox, "College attending", intended_schools=["ecu"]).result == "fail"
    assert _check(fox, "College attending", intended_schools=["Central Piedmont"]).result == "pass"
    assert _check(fox, "College attending", intended_schools=["ecu", "CPCC"]).result == "pass"
    two = _ex("Open to students planning to attend East Carolina University or the University of South Carolina.")
    assert two.destination_schools == ["East Carolina University", "University of South Carolina"]
    s2 = sch("u", "X", "Open to students accepted to the University of South Carolina.")
    assert _check(s2, "College attending", intended_schools=["usc"]).result == "pass"
    for text in ("Why are you interested in attending Central Piedmont Community College?",
                 "Must be enrolled in the College of Nursing.",
                 "Students must be admitted to the College of Engineering.",
                 "Planning to enroll at a 4-year college or university."):
        assert _ex(text).destination_schools == [], text
    # on a school's own portal the Enrollment check covers the college
    aw = sch("a", "X", "For students attending Virginia Western Community College.", source="academicworks_vt",
             school="vt", geo_scope="va")
    assert extract_rules.extract(aw).destination_schools == []


def test_out_of_state():
    for text in ("Open to out-of-state students.", "Open to non-residents of Virginia.",
                 "For non-Virginia residents."):
        c = _ex(text)
        assert c.non_resident_required is True and c.residency_states == [], text
    for text in ("Both residents and non-residents may apply.", "Covers nonresident tuition for one year.",
                 "Out-of-state students are not eligible.", "Preference given to out-of-state students.",
                 "Students transferring from an out-of-state institution must reapply."):
        assert _ex(text).non_resident_required is None, text
    vt = dict(source="academicworks_vt", school="vt", geo_scope="va")
    only = sch("o", "X", "Open to out-of-state students.", **vt)
    assert _check(only, "Residency", state="VA").result == "fail"
    assert _check(only, "Residency", state="NC").result == "pass"
    thompson = sch("t", "O. C. Thompson Scholarship", "For out-of-state students or descendants of O. C. Thompson.", **vt)
    alt = _check(thompson, "Residency", state="VA")
    assert alt.result == "unknown" and alt.weight == "restrictive"
    assert _check(sch("n", "X", "Open to non-residents of Virginia."), "Residency", state="VA").result == "fail"
    assert _check(sch("n", "X", "Open to out-of-state students."), "Residency", state="VA").result == "unknown"


def test_wp4_fields_narrow_and_carry_over():
    from scholarmatch.agents.workers import to_criteria
    from scholarmatch.matching import rubric
    from tests.conftest import empty_extraction
    fox = sch("f", "X", "Open to seniors enrolling at Central Piedmont Community College.")
    cf = extract_rules.extract(fox)
    assert rubric.pool_tier(fox, cf) == "school"
    out = sch("o", "X", "Open to out-of-state students.", source="academicworks_vt", school="vt", geo_scope="va")
    co = extract_rules.extract(out)
    assert "out-of-state students only" in rubric.narrowing(co)
    x = empty_extraction()
    c1, c2 = to_criteria(x, cf, ""), to_criteria(x, co, "")
    assert c1.destination_schools == ["Central Piedmont Community College"]
    assert c1.evidence["destination_schools"] == cf.evidence["destination_schools"]
    assert c2.non_resident_required is True
    assert c2.evidence["non_resident_required"] == co.evidence["non_resident_required"]


# ----------------------------------------------------------------------------- WP5: graduate programs, units, majors
_ECU = dict(source="academicworks_ecu", school="ecu", geo_scope="nc")
_VT = dict(source="academicworks_vt", school="vt", geo_scope="va")
_USCD = dict(source="academicworks_usc", school="usc", geo_scope="sc")


def _p(**kw):
    from scholarmatch.models import StudentProfile
    return StudentProfile(profile_id="x", **kw)


def _checks(s, p):
    from scholarmatch.matching import hard_filter
    return {h.name: h for h in hard_filter.check(s, extract_rules.extract(s), p)}


def test_graduate_programs_positive():
    for text in ("For students enrolled in the Clinical Nurse Specialist (MSN/DNP) program in the College of Nursing.",
                 "Open to nurse practitioner students.", "For students in the nurse anesthesia program.",
                 "For DNP students.", "Awarded to a student in the MSN program.",
                 "For students in the Department of Physician Assistant Studies.",
                 "For students in the School of Dental Medicine.", "For DMD candidates.",
                 "For students in the College of Veterinary Medicine.", "Open to DVM students.",
                 "For incoming students in the Virginia Tech Carilion School of Medicine.",
                 "Open to medical students.", "For students in the MD program.", "For PharmD candidates.",
                 "Open to law school students.", "For students pursuing a JD.",
                 "For students in the Master of Science in Nursing program.", "For students in the MBA program."):
        c = _ex(text)
        assert c.levels == ["graduate"], (text, c.levels)
        assert is_grounded(c.evidence["levels"], f"Example Scholarship\n{text}"), text
    assert extract_rules.extract(sch("m", "MIT Scholars", "", **_VT)).levels == ["graduate"]     # MIT, VT only
    assert extract_rules.extract(sch("c", "Growing the Future of Clinical Nurse Specialists", "", **_ECU)).levels == [
        "graduate"]                                                                                 # listing name
    # the listing also names undergraduates: graduate is added, not the only level
    assert set(_ex("Open to BSN and MSN students in the College of Nursing.").levels) == {"undergrad", "graduate"}
    assert set(_ex("Open to pre-med or medical students.").levels) == {"undergrad", "graduate"}


def test_graduate_programs_negative():
    for text in ("Open to pre-med students.", "For pre-dental students majoring in Biology.",
                 "Open to pre-veterinary students.", "For pre-PA students.", "For pre-physician assistant students.",
                 "Open to pre-law students.",
                 "Mail the application to 100 Main Street, Baltimore, MD 21201.",
                 "For nursing students who plan to become nurse practitioners.",
                 "For students who will attend medical school after graduation.",
                 "Preference given to medical students.",                      # preference stays soft
                 "For undergraduate students in the College of Nursing.",
                 "For graduates of a Pitt County high school.",
                 "Applicants must have graduated from the Chesapeake Public School system.",
                 "For nursing students with financial need."):
        assert "graduate" not in _ex(text).levels, (text, _ex(text).levels)
    assert extract_rules.extract(sch("m", "MIT Scholars", "")).levels == []          # MIT only means a degree at VT
    assert "graduate" not in extract_rules.extract(sch("m", "Scholarship for MIT alumni children", "", **_ECU)).levels
    # AcademicWorks fallback: "graduates of" is not graduate level, "graduate students" is
    assert extract_rules.extract(sch("g", "Garris", "For graduates of a Pitt County high school.", **_ECU)).levels == []
    assert extract_rules.extract(sch("u", "U", "For undergraduate students.", **_ECU)).levels == ["undergrad"]
    assert extract_rules.extract(sch("g", "G", "For graduate students in education.", **_ECU)).levels == ["graduate"]


def test_graduate_program_check():
    cns = sch("c", "CNS", "For students enrolled in the Clinical Nurse Specialist (MSN/DNP) program.", **_ECU)
    assert _checks(cns, _p(state="NC", level="hs_senior", intended_schools=["ecu"], majors=["Nursing"])
                   )["Education level"].result == "fail"
    assert _checks(cns, _p(state="NC", level="graduate", current_school="ecu", majors=["Nursing"])
                   )["Education level"].result == "pass"
    mit = sch("m", "MIT Scholars", "For students in the Master of Information Technology (MIT) program.", **_VT)
    grad = _checks(mit, _p(state="VA", level="graduate", current_school="vt", majors=["Information Technology"]))
    assert all(h.result == "pass" for h in grad.values())
    assert _checks(mit, _p(state="VA", level="undergrad", current_school="vt", majors=["Computer Science"])
                   )["Education level"].result == "fail"


def test_ordinary_nursing_awards_still_pass_an_undergraduate():
    nurse = _p(state="NC", level="undergrad", class_year="sophomore", current_school="ecu", majors=["Nursing"])
    for text in ("For nursing students.", "Applicants must be enrolled in the nursing program.",
                 "Applicants must have a declared major in the College of Nursing.",
                 "For BSN students in the College of Nursing.",
                 "Awarded to a nursing student who plans to become a nurse practitioner."):
        res = _checks(sch("n", "Nursing Award", text, **_ECU), nurse)
        assert all(h.result == "pass" for h in res.values()), (text, {k: h.result for k, h in res.items()})


def test_new_fields_win_over_broad_ones():
    fk = extract_rules.field_keys
    assert fk("Child Development and Family Relations") == {"human development"}
    assert fk("Family and Consumer Sciences") == {"human development"}
    assert fk("Human Development and Family Science") == {"human development"}
    assert fk("Addictions and Rehabilitation Studies") == {"rehabilitation"}
    assert fk("Communication Sciences and Disorders") == {"communication sciences and disorders"}
    assert fk("School of Communication") == {"communication"}
    fm = extract_rules.field_match
    assert fm(["human development"], ["Nursing"]) == "fail"
    assert fm(["rehabilitation"], ["Nursing"]) == "fail"
    assert fm(["communication sciences and disorders"], ["Communication"]) == "fail"


def test_units_and_field_wording():
    assert _ex("For a Child Development and Family Relations student.").majors == ["human development"]
    assert _ex("For nursing students with financial need.").majors == ["nursing"]
    assert _ex("For students majoring in Family and Consumer Sciences.").majors == ["human development"]
    for text in ("Open to all Virginia Tech students.", "For first-generation students.",
                 "For students with financial need.", "Preference given to nursing students."):
        assert _ex(text).majors == [], (text, _ex(text).majors)
    c = _ex("For students in the College of Health and Human Sciences.")
    assert c.majors_from_unit is True and "health sciences" in c.majors and "human development" in c.majors
    sci = _ex("Awarded to undergraduate seniors in the College of Science.")
    assert sci.majors_from_unit is True and "computer science" not in sci.majors and "biology" in sci.majors
    a_s = _ex("For students in the Thomas Harriot College of Arts and Sciences.")     # not just the `arts` field
    assert a_s.majors_from_unit and {"arts", "biology", "history"} <= set(a_s.majors) and "nursing" not in a_s.majors
    assert _ex("For students in the Department of Addictions and Rehabilitation Studies.").majors == ["rehabilitation"]
    # a named major beats the unit next to it, and "major" wording means the field is not only a unit
    both = _ex("For students in the College of Engineering majoring in Mechanical Engineering.")
    assert both.majors == ["mechanical engineering"] and not both.majors_from_unit
    assert not _ex("Applicants must have a declared major in the College of Nursing.").majors_from_unit
    # department name on the listing (AcademicWorks field) only
    d = extract_rules.extract(sch("d", "Dean's Fund", "Recognizes academic achievement.",
                                  college_or_department="College of Science Dean's Roundtable", **_VT))
    assert d.majors_from_unit is True and "physics" in d.majors


def test_department_inside_a_college_limits_to_the_department():
    """rules-8: a department award is not open to the whole college around it (ECU, seeded test profiles)."""
    pt = _p(state="SC", level="graduate", current_school="ecu", majors=["Physical Therapy"])
    csd = sch("csd", "Debby Bengala", "This scholarship is available to students enrolled in the College of Health and "
              "Human Sciences with a major in the Department of Communication Sciences and Disorders.", **_ECU)
    assert _ex(csd.description).majors == ["communication sciences and disorders"]
    assert _checks(csd, pt)["Field of study"].result == "fail"
    own = sch("pt", "Dept PT", "This scholarship is available to students enrolled in a program in the Department of "
              "Physical Therapy (PT/ PTHE) within the College of Health and Human Sciences.", **_ECU)
    assert _checks(own, pt)["Field of study"].result == "pass"
    # a department the field list cannot read: the college's fields, but never a certain pass
    cls = sch("cls", "Dept IP", "This scholarship is available to students enrolled in a program in the Department "
              "of Interdisciplinary Professions within the College of Health and Human Sciences.", **_ECU)
    assert _ex(cls.description).majors_from_unit is True
    assert _checks(cls, pt)["Field of study"].result == "unknown"
    bio = _p(state="VA", level="undergrad", class_year="senior", current_school="ecu", majors=["Biology"])
    for text in ("This Thomas Harriot College of Arts and Sciences scholarship is awarded to undergraduate students in "
                 "the Department of Physics.",
                 "This fund provides scholarships to students in the Thomas Harriot College of Arts and Sciences with "
                 "majors in the Department of Psychology."):
        assert _checks(sch("x", "Dept", text, **_ECU), bio)["Field of study"].result == "fail", text
    music = _p(state="NC", level="undergrad", class_year="sophomore", current_school="ecu",
               majors=["Music Education"])
    theatre = sch("th", "Theatre", "This College of Fine Arts and Communication, School of Theatre and Dance "
                  "scholarship is open to both graduate and undergraduate students who are enrolled full-time.", **_ECU)
    assert _checks(theatre, music)["Field of study"].result == "fail"
    # units joined by "or" are alternatives: both count
    either = _ex("For students in the College of Engineering or the Department of Physics.")
    assert {"engineering", "physics"} <= set(either.majors)


def test_more_majors_are_recognised():
    """rules-9: a major outside the field list made every major-limited award "Verify" (Marine Science vs nursing)."""
    tyler = _p(state="SC", level="undergrad", class_year="junior", current_school="usc", majors=["Marine Science"])
    nurse = sch("n", "Nursing award", "Awarded to a junior or senior majoring in nursing.", **_USCD)
    assert _checks(nurse, tyler)["Field of study"].result == "fail"
    marine = sch("m", "Marine award", "For students majoring in marine science.", **_USCD)
    assert _checks(marine, tyler)["Field of study"].result == "pass"
    assert extract_rules.field_match(["biology"], ["Marine Biology"]) == "pass"
    for major, field in (("Sports Medicine", "athletic training"), ("Medical Laboratory Science",
                         "clinical laboratory science"), ("Speech Pathology", "communication sciences and disorders"),
                         ("Anthropology", "anthropology"), ("Public Administration", "political science"),
                         ("Astronomy", "physics"), ("Environmental Studies", "natural resources")):
        assert field in extract_rules.field_keys(major), (major, extract_rules.field_keys(major))
    fk = extract_rules.field_keys
    assert "medicine" not in fk("Sports Medicine") and "medicine" not in fk("Medical Laboratory Science")
    assert fk("Campus Recreation and Wellness (CRW) student employees") == set()     # a job, not a major
    assert fk("Recreation Sciences") == {"recreation"}
    for vague in ("Undecided", "Liberal Studies", "Interdisciplinary Studies"):
        assert fk(vague) == set()                          # still unknown: nothing to compare


def test_graduate_awards_stay_graduate():
    """rules-10: graduate awards no longer reach undergraduates through generic wording ("full-time students"),
    program letters (MACC, IMBA, MHR, MSA), "graduate fellowship" or a name such as "Graduate Fellowship"."""
    def lv(name, text, **kw):
        return extract_rules.extract(sch("g", name, text, **(kw or _ECU))).levels
    assert lv("Maxwell Graduate Music Fellowship", "This fellowship will be awarded to graduate students enrolled as "
              "full-time students in the School of Music.") == ["graduate"]
    assert lv("Darla Moore Fellowships - MBAs", "Graduate fellowships", **_USCD) == ["graduate"]
    assert lv("MACC Fellowships", "Fund is to provide fellowship support to MACC students.", **_USCD) == ["graduate"]
    assert lv("Clevenger/MHR Alumni Fellowships", "Fellowship awarded to students in the MHR program.",
              **_USCD) == ["graduate"]
    assert lv("RSM Accounting", "This award is for a full-time student in the MSA program.") == ["graduate"]
    assert lv("McDaniel Scholarship (Grad)", "This scholarship is specifically for Biology majors.") == ["graduate"]
    assert lv("Bodo Nischan Memorial Graduate Scholarship in History", "Awarded for excellence in history.") == ["graduate"]
    assert lv("Graduate Security Studies", "Awarded to incoming graduate students pursuing a Master of Science in "
              "Security Studies. Students must have an undergraduate GPA of 3.2 or higher.") == ["graduate"]
    assert lv("Taylor Graduate Fellowship", "For a full-time graduate student in the MSA program who is a graduate "
              "of a Pitt County high school.") == ["graduate"]
    # undergraduates named next to the graduate wording keep both levels
    assert set(lv("Marchant Nursing", "For a student in the upper division or a MSN program. Requires 3.0 for "
                  "undergrads or 3.5 for graduate students.")) == {"undergrad", "graduate"}
    assert set(lv("Coastal Plains CPA", "This award is for a full-time student in the Accounting or MSA programs.")) \
        == {"undergrad", "graduate"}
    assert set(lv("Nicholson", "Awarded to a Senior or graduate accounting student.", **_USCD)) == {"undergrad", "graduate"}
    assert set(lv("Eckstein Military", "For a veteran majoring in a program of the College of Business (graduate or "
                  "undergraduate).")) == {"undergrad", "graduate"}
    # "Jane Doe, Ph.D." in a name is a person, not a doctoral award
    assert lv("The Mike Harris, Ph.D. Scholarship", "For sophomores, juniors, and seniors in business.") == ["undergrad"]
    assert lv("McDaniel Scholarship (Undergrad)", "This scholarship is for Biology majors.") in ([], ["undergrad"])
    # a future perk is not the level: "guaranteed admission into the MBA or MSA program"
    assert lv("Business Scholar Award", "For incoming freshmen. Recipients are guaranteed admission into the ECU MBA "
              "or MSA program upon completion of their undergraduate degree.") == ["hs_senior"]
    # the hard filter: an undergraduate is ruled out, a graduate student is not
    ug = _p(state="SC", level="undergrad", class_year="junior", current_school="usc", majors=["Business"])
    gr = _p(state="SC", level="graduate", current_school="usc", majors=["Business"])
    mba = sch("m", "Darla Moore Fellowships - MBAs", "Graduate fellowships", **_USCD)
    assert _checks(mba, ug)["Education level"].result == "fail"
    assert _checks(mba, gr)["Education level"].result == "pass"


def test_rows_that_are_not_one_award_are_left_out():
    """rules-11: counselor-page links to lists / search sites / tips, and funds that only support a university
    program, are not awards a student applies for."""
    def link(name, **kw):
        base = dict(amount_raw="", amount_min=None, amount_max=None)
        base.update(kw)
        return sch("l", name, "", source="gsite_northmeck", geo_scope="nc",
                   extra={"section": "Scholarships", "parse": "link_only"}, **base)
    for name in ("Mega List of Scholarships", "The Impactful Scholarship Search", "StudentScholarships.org",
                 "Don't Fall for These 5 Scholarship Scams", "Scholarship Tips", "ScholarMe", "Weird Scholarships",
                 "NEW CMS Scholarship Website!!", "The Scholarship System (The ultimate list of scholarships for women)"):
        assert scam.not_an_award(link(name)), name
    assert not scam.not_an_award(link("Hispanic Scholarship Fund"))           # reads like one award: kept
    assert not scam.not_an_award(link("Mega List of Scholarships", amount_raw="$1,000"))   # has award details
    fund = sch("f", "Real Estate Excellence Fund", "To provide support for the Program in Real Estate at Virginia Tech.", **_VT)
    assert "university program" in scam.not_an_award(fund)
    kept = sch("k", "Fintchre Fund", "This scholarship provides general scholarship support to the College of "
               "Engineering and Technology.", **_ECU)
    assert not scam.not_an_award(kept)
    anyone = _p(state="NC", level="hs_senior", intended_schools=["vt"])
    assert _checks(fund, anyone)["Award type"].result == "fail"
    # rules-11 extras: "studying MSE" is materials science; "doing a Summer internship" limits the group
    assert "materials science" in _ex("For undergraduate or graduate students studying MSE.").majors
    assert _ex("Awarded to students in the energy field doing a Summer internship in Russia.").restricted_groups


def test_fallback_awards_and_amount_sentences():
    """rules-12: "lived at the Masonic Orphanage … If no such applicant exists, … an incoming freshman from Pitt
    County" has two ways in; "up to $7,500 for their sophomore, junior and senior years" is not an eligibility rule."""
    text = ("This scholarship will be awarded to a student that graduated from or lived at the Masonic Orphanage in "
            "Oxford, NC. If no such applicant exists, the scholarship will go to an incoming freshman from Pitt County, NC.")
    gilbert = sch("gil", "Gilbert", text, **_ECU)
    c = _ex(text, **_ECU)
    assert c.localities == ["Pitt County"] and c.restricted_groups
    kai = _p(state="NC", level="hs_senior", intended_schools=["ecu"])                 # no county given
    ch = _checks(gilbert, kai)
    assert ch["Locality"].result == "unknown" and ch["Specific group"].result == "unknown"
    hannah = _p(state="NC", county="Pitt", level="hs_senior", intended_schools=["ecu"], no_special_affiliations=True)
    ch = _checks(gilbert, hannah)
    assert ch["Locality"].result == "pass"
    assert ch["Specific group"].result == "unknown" and ch["Specific group"].weight == "restrictive"   # not a fail
    wake = _p(state="NC", county="Wake", level="hs_senior", intended_schools=["ecu"])
    assert _checks(gilbert, wake)["Locality"].result == "unknown"                    # the orphanage route remains
    palmetto = sch("pf", "Palmetto Fellows Scholarship", "The Palmetto Fellows Scholarship is a merit-based program "
                   "recognizing the most academically talented high school seniors. Palmetto Fellows may receive up to "
                   "$6,700 their freshman year and up to $7,500 for their sophomore, junior and senior years.",
                   source="sc_che", geo_scope="sc")
    pc = extract_rules.extract(palmetto)
    assert pc.levels == ["hs_senior"] and pc.class_years == []
    junior = _p(state="SC", level="undergrad", class_year="junior", current_school="usc")
    assert _checks(palmetto, junior)["Education level"].result == "fail"


def test_unit_check_is_never_a_certain_pass():
    nurse = _p(state="NC", level="undergrad", current_school="ecu", majors=["Nursing"])
    hhs = sch("h", "Pecheles", "For students in the College of Health and Human Sciences.", **_ECU)
    h = _checks(hhs, nurse)["Field of study"]
    assert h.result == "unknown" and "College of Health and Human Sciences" in h.detail
    kin = _p(state="NC", level="undergrad", current_school="ecu", majors=["Kinesiology"])
    assert _checks(hhs, kin)["Field of study"].result == "pass"             # the unit names the student's field
    sci = sch("s", "Dean's Roundtable", "Awarded to undergraduate seniors in the College of Science.", **_VT)
    cs = _p(state="VA", level="undergrad", class_year="senior", current_school="vt", majors=["Computer Science"])
    assert _checks(sci, cs)["Field of study"].result == "fail"
    bio = cs.model_copy(update={"majors": ["Biology"]})
    assert _checks(sci, bio)["Field of study"].result == "pass"
    clahs = sch("c", "Hughes", "For students in the College of Liberal Arts and Human Sciences (CLAHS).", **_VT)
    assert _checks(clahs, cs)["Field of study"].result == "fail"
    assert _checks(clahs, cs.model_copy(update={"majors": ["History"]}))["Field of study"].result == "pass"


def test_declared_major():
    for text in ("Applicants must have a declared major in the College of Nursing.",
                 "Students must be admitted to the College of Nursing.",
                 "Applicants must be enrolled in the nursing program.",
                 "Must be accepted into the Physical Therapy program."):
        c = _ex(text)
        assert c.declared_major_required is True, text
        assert is_grounded(c.evidence["declared_major_required"], f"Example Scholarship\n{text}"), text
    for text in ("Students who have not yet declared a major in nursing may apply.",
                 "Open to students enrolled in a degree program at ECU.",
                 "For pre-nursing students who intend to apply to the nursing program.",
                 "For nursing students with financial need.",
                 "Preference given to students admitted to the nursing program."):
        assert not _ex(text).declared_major_required, text
    legion = sch("l", "American Legion Post #39", "Applicants must be enrolled in the nursing program.", **_ECU)
    hs = _checks(legion, _p(state="NC", level="hs_senior", intended_schools=["ecu"], majors=["Nursing"]))
    assert hs["Field of study"].result == "unknown" and "declared major" in hs["Field of study"].detail
    ug = _checks(legion, _p(state="NC", level="undergrad", current_school="ecu", majors=["Nursing"]))
    assert ug["Field of study"].result == "pass"
    assert _checks(legion, _p(state="NC", level="hs_senior", intended_schools=["ecu"], majors=["Biology"])
                   )["Field of study"].result == "fail"                    # a different field still fails


def test_rising_class_years():
    s = sch("r", "Morris", "For rising seniors majoring in Multimedia Journalism.", **_VT)
    c = extract_rules.extract(s)
    assert c.class_years == ["junior", "senior"]
    year = lambda y: _checks(s, _p(state="VA", level="undergrad", class_year=y, current_school="vt",
                                   majors=["Journalism"]))["Class year"].result
    assert year("junior") == "pass" and year("senior") == "unknown" and year("sophomore") == "fail"
    soph = sch("r2", "Soph", "For rising sophomores in good academic standing.", **_VT)
    assert extract_rules.extract(soph).class_years == ["freshman", "sophomore"]
    assert _checks(soph, _p(state="VA", level="hs_senior", intended_schools=["vt"]))["Education level"].result == "fail"
    plain = sch("p", "Seniors", "For seniors and rising seniors.", **_VT)
    assert _checks(plain, _p(state="VA", level="undergrad", class_year="senior", current_school="vt")
                   )["Class year"].result == "pass"


def test_locality_with_another_way_in():
    tyo = sch("t", "Time Out Youth Scholarship",
              "Resident of Mecklenburg, Union, Iredell Counties or have accessed Time Out Youth programming.")
    h = _check(tyo, "Locality", county="Wake")
    assert h.result == "unknown" and h.weight == "restrictive"
    assert _check(tyo, "Locality", county="Union").result == "pass"
    watson = sch("w", "Watson Scholarship", "For students from Northampton or Accomack counties.")
    assert _check(watson, "Locality", county="Henrico").result == "fail"      # "or" between places is not a way in
    moss = sch("m", "Moss Scholarship", "For graduates of Radford High School or high schools in Montgomery County.")
    assert _check(moss, "Locality", county="Loudoun").result == "fail"


def test_wp5_fields_carry_over():
    from scholarmatch.agents.workers import to_criteria
    from tests.conftest import empty_extraction
    rules = _ex("For students in the College of Health and Human Sciences. Applicants must be enrolled in the "
                "nursing program.")
    assert rules.declared_major_required and not rules.majors_from_unit    # nursing is named, so not unit-only
    unit = _ex("For students in the College of Health and Human Sciences.")
    x = empty_extraction(majors=["Health and Human Sciences"])
    c1, c2 = to_criteria(x, rules, ""), to_criteria(x, unit, "")
    assert c1.declared_major_required is True and c1.evidence["declared_major_required"] == \
        rules.evidence["declared_major_required"]
    assert c2.majors_from_unit is True and c2.evidence["majors_from_unit"] == unit.evidence["majors_from_unit"]


# ----------------------------------------------------------------------------- WP6: SC CHE programs
def _che_rows():
    return {s.source_id: s for s in state_aid.parse_che(rd("sc_che.html"))[0]}


def test_min_age_positive():
    cases = {
        "South Carolina residents who are at least 60 years old are eligible.": 60,
        "Applicants must be at least 25 years of age.": 25,
        "Open to students age 30 or older returning to school.": 30,
        "For adult learners 25 years or older.": 25,
        "Applicants must be over the age of 21.": 21,
        "The minimum age is 18.": 18,
    }
    for text, age in cases.items():
        c = _ex(text)
        assert c.min_age == age, text
        assert is_grounded(c.evidence["min_age"], text)
    name_only = extract_rules.extract(sch("o", "Free Tuition for Residents Over 60",
                                          "Tuition is waived on a space-available basis."))
    assert name_only.min_age == 60


def test_min_age_negative():
    for text in ("Preference given to applicants at least 25 years old.",          # preference: soft
                 "The foundation has supported students for over 50 years.",
                 "Over 20 scholarships are awarded each year.",
                 "Students over 25 are not eligible.",
                 "Awarded to 60 students each year.",
                 "Founded 60 years ago by alumni."):
        assert _ex(text).min_age is None, text


def test_age_check():
    from scholarmatch.matching.hard_filter import age_check
    assert age_check(60, _p(age=62)).result == "pass"
    young = age_check(60, _p(age=45))
    assert young.result == "fail" and "45" not in young.detail            # never repeats the student's age
    senior = age_check(60, _p(level="hs_senior"))
    assert senior.result == "fail" and "assumed" in senior.detail          # the stated assumption
    adult = age_check(60, _p(level="undergrad"))
    assert adult.result == "unknown" and adult.weight == "restrictive"
    eighteen = age_check(18, _p(level="hs_senior"))                        # not an adult-learner award
    assert eighteen.result == "unknown" and eighteen.weight == "normal"


def test_institution_types_positive_and_negative():
    pos = {
        "The scholarship is a statewide technical college scholarship program.": ["technical"],
        "A resource for residents at two-year public or independent institutions.": ["two_year"],
        "Must be enrolled at a community college in North Carolina.": ["two_year"],
        "For students attending a four-year institution.": ["four_year"],
    }
    for text, kinds in pos.items():
        c = _ex(text)
        assert c.institution_types == kinds, text
        assert is_grounded(c.evidence["institution_types"], text)
    for text in ("Enrolled in a two-year or four-year program at eligible institutions.",
                 "Open to transfer students from a community college.",
                 "Applicants must have earned an associate's degree at a community college.",
                 "Preference given to students at technical colleges.",
                 "Technical college students are not eligible."):
        assert _ex(text).institution_types == [], text
    # a school's own portal: the school is known, so no kind-of-college limit is read
    assert _ex("Must be enrolled at a community college.", **_VT).institution_types == []


def test_type_of_college_check():
    from scholarmatch.matching.hard_filter import institution_check
    tech = ["technical"]
    assert institution_check(tech, _p(current_school="usc")).result == "fail"
    assert institution_check(tech, _p(intended_schools=["usc", "ecu"])).result == "fail"
    assert institution_check(tech, _p(current_school="Midlands Technical College")).result == "pass"
    assert institution_check(["two_year"], _p(current_school="Central Piedmont Community College")).result == "pass"
    assert institution_check(tech, _p()).result == "unknown"
    assert institution_check(tech, _p(current_school="Some Other College")).result == "unknown"
    assert institution_check(["four_year"], _p(intended_schools=["vt"])).result == "pass"
    assert institution_check(["four_year"], _p(current_school="Midlands Technical College")).result == "fail"


def test_enhancement_text_is_not_a_major_limit():
    rows = _che_rows()
    for sid in ("life-scholarship", "palmetto-fellows-scholarship"):
        c = extract_rules.extract(rows[sid])
        assert c.majors == [] and not c.declared_major_required, sid
    assert _ex("Students may receive an additional $2,500 for STEM and mathematics majors.").majors == []
    assert _ex("Applicants must be majoring in mathematics.").majors == ["mathematics"]


def test_sc_che_programs_for_eligible_students():
    """Plan WP6: an SC resident (citizen, GPA 3.2) keeps LIFE and HOPE; a 62-year-old SC resident passes Free Tuition;
    a technical-college student keeps SC WINS."""
    rows = _che_rows()
    results = lambda s, p: {h.result for h in _checks(s, p).values()}
    sc = dict(state="SC", us_citizen_or_resident=True, gpa=3.2)
    hs = _p(level="hs_senior", intended_schools=["usc"], **sc)
    for sid in ("life-scholarship", "south-carolina-hope-scholarship-freshmen", "palmetto-fellows-scholarship"):
        assert "fail" not in results(rows[sid], hs), sid
    older = _p(level="undergrad", age=62, **sc)
    assert _checks(rows["free-tuition-for-residents-over-60"], older)["Age"].result == "pass"
    assert "fail" not in results(rows["free-tuition-for-residents-over-60"], older)
    tech = _p(level="undergrad", current_school="Midlands Technical College", **sc)
    wins = "south-carolina-workforce-industry-needs-scholarship-sc-wins"
    assert _checks(rows[wins], tech)["Type of college"].result == "pass"
    assert "fail" not in results(rows[wins], tech)
    assert _checks(rows["lottery-tuition-assistance"], tech)["Type of college"].result == "pass"
    usc = _p(level="undergrad", current_school="usc", **sc)
    assert _checks(rows["lottery-tuition-assistance"], usc)["Type of college"].result == "fail"


def test_national_guard_group():
    from scholarmatch.matching.hard_filter import group_check
    for text in ("Open to Army National Guard members enrolled full time.",
                 "Applicants must be serving in the South Carolina Army National Guard.",
                 "Financial assistance to members of the South Carolina Army and Air National Guard."):
        assert any("National Guard" in g for g in _ex(text).restricted_groups), text
    assert _ex("Preference given to members of the National Guard.").restricted_groups == []
    groups = ["members of the South Carolina Army and Air National Guard"]
    assert group_check(groups, _p(military_affiliation=False)).result == "fail"
    assert group_check(groups, _p()).result == "unknown"
    assert group_check(groups, _p(military_affiliation=True)).result == "unknown"   # a veteran's child is not a member
    assert group_check(groups, _p(affiliations=["SC Army National Guard"])).result == "pass"
    cap = _che_rows()["south-carolina-national-guard-college-assistance-program-scng-cap"]
    assert _checks(cap, _p(state="SC", military_affiliation=False))["Specific group"].result == "fail"


def test_wp6_fields_carry_over():
    from scholarmatch.agents.workers import to_criteria
    from tests.conftest import empty_extraction
    rules = _ex("Residents who are at least 60 years old. For a statewide technical college scholarship program.")
    assert rules.min_age == 60 and rules.institution_types == ["technical"]
    x = empty_extraction()
    c = to_criteria(x, rules, "")
    assert c.min_age == 60 and c.institution_types == ["technical"]
    assert c.evidence["min_age"] == rules.evidence["min_age"]
    assert c.evidence["institution_types"] == rules.evidence["institution_types"]


def _supplement(tmp_path, rows):
    import csv
    path = tmp_path / "sc_che.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source_id", "requirement", "source_url"])
        w.writerows(rows)
    return tmp_path


def test_supplement_merge(tmp_path):
    """Made-up requirement text, only to test the merge mechanism; the real values are typed by the user."""
    from scholarmatch.ingest import supplements
    life = _che_rows()["life-scholarship"]
    url = "https://example.org/rules.pdf"
    text = "Students must be U.S. citizens or permanent residents."
    d = _supplement(tmp_path, [
        ["life-scholarship", text, url],
        ["life-scholarship", "TODO(user): type the GPA requirement from the PDF", url],      # placeholder: ignored
        ["life-scholarship", "An unsourced line is ignored.", ""],                           # no URL: ignored
        ["#life-scholarship", "A commented-out line is ignored.", url],
    ])
    merged = supplements.apply(life, d)
    assert merged.eligibility == text
    assert merged.confidence == "medium" and url in merged.sources
    assert merged.extra["supplement"] == [{"requirement": text, "source_url": url}]
    assert supplements.apply(merged, d) == merged                              # idempotent (re-ingesting an export)
    assert life.confidence == "high" and life.eligibility == ""                # the input row is not modified
    c = extract_rules.extract(merged)
    assert c.us_citizen_or_resident_required
    assert is_grounded(c.evidence["us_citizen_or_resident_required"], merged.full_text())
    assert _checks(merged, _p(state="SC", us_citizen_or_resident=False))["Citizenship"].result == "fail"
    other = _che_rows()["palmetto-fellows-scholarship"]
    assert supplements.apply(other, d) is other                                # other programs untouched
    plain = sch("x", "X", "text")
    assert supplements.apply(plain, d) is plain                                # other sources untouched


def test_shipped_supplement_rows_point_at_the_programs_pdfs():
    """Every row of the real supplement file names an SC CHE program and one of that program's own PDF links, and no
    placeholder text is ever merged."""
    import csv
    from scholarmatch.ingest import supplements
    rows = _che_rows()
    with (supplements.SUPPLEMENT_DIR / "sc_che.csv").open(encoding="utf-8-sig", newline="") as f:
        lines = list(csv.DictReader(f))
    assert lines
    for line in lines:
        s = rows[line["source_id"]]
        assert line["source_url"] in {d["url"] for d in s.extra["documents"]}, line
        assert "TODO" not in supplements.apply(s).eligibility


def test_supplements_folder_is_not_a_scholarship_source():
    from scholarmatch.scrapers import manual
    assert all(s.source != "sc_che" for s in manual.load_all())


def test_long_single_token_extracts_quickly():
    """Listing text is untrusted: a 20,000-character token with no spaces must not make extraction quadratic."""
    import time
    for token in ("A" * 20_000, "Ab" * 10_000, "1" * 20_000, "A-" * 10_000):
        s = sch("long", "Long Token", token)
        start = time.perf_counter()
        extract_rules.extract(s)
        assert time.perf_counter() - start < 0.5, token[:4]


# ----------------------------------------------------------------------------- WP7: Extractor merge with the rules
def _fe(**quotes):
    from scholarmatch.models import FieldEvidence
    return [FieldEvidence(field=f, quote=q) for f, q in quotes.items()]


def test_to_criteria_merge_policy():
    from scholarmatch.agents.workers import HARD_FIELDS, to_criteria, ungrounded_fields
    from scholarmatch.models import Criteria, ExtractedCriteria
    from tests.conftest import empty_extraction
    s = sch("m", "Example Scholarship",
            "Open to students from Northampton or Accomack counties. Students from Chincoteague may also apply. "
            "Applicants must be at least 21 years old. Minimum GPA of 3.0 required.")
    rules, text = extract_rules.extract(s), s.full_text()
    assert rules.min_age == 21 and rules.min_gpa == 3.0 and rules.gender is None
    x = empty_extraction(localities=["Chincoteague"], min_age=25, min_gpa=3.5, gender="female",
                         evidence=_fe(localities="Students from Chincoteague may also apply",
                                      min_age="NOT IN THE LISTING AT ALL", min_gpa="Minimum GPA of 3.0 required",
                                      gender="female students only, invented"))
    assert set(ungrounded_fields(x, text)) == {"min_age", "gender"}
    c = to_criteria(x, rules, text)
    # list field: union, rule entries first, the rule's evidence kept
    assert c.localities[:2] == rules.localities and c.localities[-1] == "Chincoteague"
    assert c.evidence["localities"] == rules.evidence["localities"] and "localities" not in c.from_rules
    # ungrounded scalar: rule value with rule evidence; an ungrounded LLM-only restriction is dropped
    assert c.min_age == 21 and c.evidence["min_age"] == rules.evidence["min_age"] and "min_age" in c.from_rules
    assert c.gender is None and "gender" not in c.evidence
    assert any(n.startswith("gender: AI extraction had no supporting quote") for n in c.notes)
    # grounded scalar that differs from the rules: the LLM value, with a note
    assert c.min_gpa == 3.5 and any(n.startswith("min_gpa: rules read 3.0") for n in c.notes)
    assert all(f in Criteria.model_fields and f in ExtractedCriteria.model_fields for f in HARD_FIELDS)


def test_to_criteria_keeps_rule_graduate_level_and_class_years():
    from scholarmatch.agents.workers import to_criteria
    from tests.conftest import empty_extraction
    cns = sch("c", "Clinical Nurse Specialist Scholarship", "For students in the Clinical Nurse Specialist program.")
    rising = sch("r", "Rising Seniors Award", "Open to rising seniors in any major.")
    assert extract_rules.extract(cns).levels == ["graduate"]
    assert extract_rules.extract(rising).class_years == ["junior", "senior"]
    for s in (cns, rising):
        rules = extract_rules.extract(s)
        c = to_criteria(empty_extraction(), rules, s.full_text())
        assert c.levels == rules.levels and c.class_years == rules.class_years
        assert c.evidence.get("levels") == rules.evidence.get("levels")
        assert c.evidence.get("class_years") == rules.evidence.get("class_years")


def test_rule_only_undergrad_level_keeps_rule_meaning_in_llm_mode():
    from scholarmatch.agents.workers import to_criteria
    from scholarmatch.matching import hard_filter
    from scholarmatch.models import StudentProfile
    from tests.conftest import empty_extraction
    s = sch("u", "Current Students Award", "Open to currently enrolled undergraduate students.")
    rules = extract_rules.extract(s)
    assert rules.levels == ["undergrad"]
    senior = StudentProfile(profile_id="x", level="hs_senior")

    def level(c):
        return next(h for h in hard_filter.check(s, c, senior) if h.name == "Education level").result

    assert level(rules) == "unknown"
    assert level(to_criteria(empty_extraction(), rules, s.full_text())) == "unknown"       # carried from rules
    confirmed = empty_extraction(levels=["undergrad"], evidence=_fe(levels="currently enrolled undergraduate students"))
    assert level(to_criteria(confirmed, rules, s.full_text())) == "fail"                 # the Extractor confirmed it


def test_to_criteria_new_fields_from_the_extractor():
    from scholarmatch.agents.workers import to_criteria
    from tests.conftest import empty_extraction
    s = sch("n", "Example Scholarship", "For students in the College of Health and Human Sciences. "
            "Open to students at a two-year college.")
    rules = extract_rules.extract(s)
    x = empty_extraction(
        destination_schools=["Lord Fairfax Community College"], institution_types=["two_year"], min_age=30,
        non_resident_required=True,
        evidence=_fe(destination_schools="Lord Fairfax Community College",
                     institution_types="Open to students at a two-year college"))
    c = to_criteria(x, rules, s.full_text())
    assert c.destination_schools == [] and c.min_age is None and c.non_resident_required is None   # ungrounded
    assert c.institution_types == ["two_year"]
    assert c.majors == rules.majors and c.majors_from_unit is True                                # rule flag kept
    # majors only the Extractor found: `majors_from_unit` is recomputed from its quote
    bare = rules.model_copy(update={"majors": [], "majors_from_unit": None, "evidence": {}})
    unit_quote = "students in the College of Health and Human Sciences"
    cu = to_criteria(empty_extraction(majors=["health sciences"], evidence=_fe(majors=unit_quote)), bare, s.full_text())
    assert cu.majors == ["health sciences"] and cu.majors_from_unit is True
    assert cu.evidence["majors_from_unit"] == unit_quote
    nurse = sch("q", "Example Scholarship", "Applicants must be majoring in nursing.")
    cn = to_criteria(empty_extraction(majors=["nursing"], evidence=_fe(majors="majoring in nursing")), bare,
                     nurse.full_text())
    assert cn.majors == ["nursing"] and cn.majors_from_unit is None


def test_majors_only_from_unit():
    assert extract_rules.majors_only_from_unit("For students in the College of Health and Human Sciences.")
    assert not extract_rules.majors_only_from_unit("Applicants must be majoring in nursing.")
    assert not extract_rules.majors_only_from_unit("Students majoring in a field in the College of Engineering.")
    assert not extract_rules.majors_only_from_unit("")


def test_extractor_schema_and_prompt_cover_the_new_fields():
    from scholarmatch import config
    from scholarmatch.agents.workers import EXTRACTOR_SYSTEM, FILTER_SYSTEM, HARD_FIELDS, _DATA_RULE, _QUOTE_RULE
    from scholarmatch.models import ExtractedCriteria
    schema = ExtractedCriteria.model_json_schema()
    new = ("restricted_groups", "destination_schools", "non_resident_required", "declared_major_required", "min_age",
           "institution_types")
    for f in new:
        assert f in schema["required"] and f"- {f}:" in EXTRACTOR_SYSTEM and f in HARD_FIELDS
    assert set(schema["required"]) == set(schema["properties"])          # every field required, as before
    assert '"member of 4-H"' in EXTRACTOR_SYSTEM.split("- restricted_groups:")[1]
    assert "4-H" not in EXTRACTOR_SYSTEM.split("- soft_criteria:")[1].split("- residency_states:")[0]
    for prompt in (EXTRACTOR_SYSTEM, FILTER_SYSTEM):
        assert _DATA_RULE in prompt
    assert _QUOTE_RULE in EXTRACTOR_SYSTEM and _QUOTE_RULE in FILTER_SYSTEM
    assert 'When in doubt choose "uncertain"' in FILTER_SYSTEM and "restricted_groups" in FILTER_SYSTEM
    assert config.PROMPT_VERSION == "p5"


# --- WP8 / rules-7: cases found on the real VT listings (re-scrape 2026-11-14) -----------------------------------
def _aw(sid, name, desc, questions=(), **kw):
    return sch(sid, name, desc, source="academicworks_vt", school="vt", geo_scope="va",
               extra={"supplemental_questions": list(questions), "detail_fetched": True}, **kw)


def test_supplemental_questions_are_not_eligibility_rules():
    s = _aw("q", "Smithfield Foundation Scholarship",
            "Available for students who are dependent children or dependent grandchildren of a current full-time or "
            "retired employee of Smithfield Foods who also exhibit academic achievement.",
            ["Are you interested in learning more about Smithfield Foods Summer Internship Program for rising Seniors?"])
    c = extract_rules.extract(s)
    assert c.class_years == [] and c.levels == []
    assert c.restricted_groups and "dependent children" in c.restricted_groups[0]
    assert "rising Seniors" in s.full_text() and "rising Seniors" not in s.full_text(questions=False)


def test_parent_employed_by_wording_is_a_group_limit():
    c = extract_rules.extract(_aw("m", "Merryman Public Pupil Transportation (School Bus) Scholarship",
        "A one-time scholarship awarded to incoming undergraduate students who have a parent, grandparent, or legal "
        "guardian employed by or retired from a Virginia public school pupil transportation operation."))
    assert c.restricted_groups and c.levels == ["hs_senior"]


def test_transfer_after_associate_degree_and_veterans_benefits_note():
    c = extract_rules.extract(_aw("v", "VCCS Transfer Achievement Scholarship",
        "Provides financial assistance to full time undergraduate students transferring to Virginia Tech after "
        "completion of an associate degree at a Virginia Community College System institution. Notes: Receipt of "
        "veterans’ benefits may affect the amount of the scholarship."))
    assert any("transferring" in g for g in c.restricted_groups)
    assert c.military_affiliation_required is None


def test_clause_before_with_preference_is_still_a_rule():
    c = extract_rules.extract(_aw("c", "Cobb Office Products, Inc. Scholarship",
        "A merit based scholarship awarded to students based on academic achievement of at least a 3.0 GPA, "
        "extracurricular leadership and community service with preference to children of employees of Cobb."))
    assert c.min_gpa == 3.0
    assert c.restricted_groups == []                      # the preference part stays soft
    soft = extract_rules.extract(_aw("n", "Nursing Award", "Nursing students are preferred. Open to all majors."))
    assert soft.majors == []


def test_graduate_during_the_year_and_named_college_year_mean_undergrad():
    c = extract_rules.extract(_aw("t", "C.T. Tate Distinguished Co-op Senior Award",
        "Be a Senior Co-op student in good standing. Graduate during the academic year in which the award is presented."))
    assert c.levels == ["undergrad"] and c.class_years == ["senior"]


def test_ssd_diabetes_and_accommodation_notice():
    ssd = extract_rules.extract(_aw("b", "Buzz's Bunch Scholarship",
        "The applicant must be recognized as a student with a disability by Services for Students with Disabilities."))
    assert ssd.restricted_groups
    dia = extract_rules.extract(_aw("g", "Graham Stedman Neal Diabetes Fund",
        "Provides support for students whose lives have been impacted by type 1 diabetes, type 2 diabetes, or other "
        "autoimmune diseases."))
    assert dia.restricted_groups
    note = extract_rules.extract(_aw("a", "Austin Michelle Cloyd Social Justice Scholarship",
        "All current undergraduate and graduate students are invited to apply. If you are an individual with a "
        "disability and desire an accommodation, welcome!"))
    assert note.disability_required is None


def test_vtcsom_is_medical_school_on_vt_rows_only():
    text = "Awarded to up to 5 talented incoming VTCSOM students annually."
    assert extract_rules.extract(_aw("i", "IMPACT Scholarships", text)).levels == ["graduate"]
    assert "graduate" not in extract_rules.extract(sch("i2", "IMPACT", text)).levels


def test_provider_calls_in_flight_are_capped_across_llm_objects(monkeypatch):
    """VT ARC rejects more than 10 calls in flight per user (429). One cap covers every run in the process (WP8)."""
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    from pydantic import BaseModel
    from scholarmatch import config
    from scholarmatch import llm as llm_mod

    class Out(BaseModel):
        n: int

    state = {"now": 0, "peak": 0}
    guard = threading.Lock()

    class SlowLLM(llm_mod.LLM):
        name = "slow"

        def _structured(self, role, system, user, schema):
            with guard:
                state["now"] += 1
                state["peak"] = max(state["peak"], state["now"])
            time.sleep(0.05)
            with guard:
                state["now"] -= 1
            return schema(n=1), 1, 1

    monkeypatch.setattr(config, "LLM_MAX_INFLIGHT", 2)
    monkeypatch.setattr(llm_mod, "_INFLIGHT", None)
    monkeypatch.setattr(llm_mod.db, "cache_put", lambda *a, **k: None)   # 8 threads writing SQLite is not the point
    a, b = SlowLLM(), SlowLLM()                      # two runs, one shared limit
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda i: (a if i % 2 else b).structured("x", "s", f"u{i}", Out, use_cache=False), range(12)))
    assert state["peak"] == 2


def test_openai_compat_backoff_retries_busy_answers_only():
    """WP8: 429 / 5xx are waited out; a timeout is not retried (the server is still working on the first request)."""
    from scholarmatch.llm.openai_compat import call_with_backoff

    class Busy(Exception):
        pass

    class Timeout(Exception):
        pass

    slept, calls = [], {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise Busy()
        return "ok"

    assert call_with_backoff(flaky, (Busy,), pauses=(1, 2, 3), sleep=slept.append) == "ok" and slept == [1, 2]

    def slow():
        calls["n"] += 1
        raise Timeout()

    calls["n"], slept[:] = 0, []
    try:
        call_with_backoff(slow, (Busy,), pauses=(1, 2), sleep=slept.append)
    except Timeout:
        pass
    assert calls["n"] == 1 and slept == []


def test_survey_and_release_forms_are_not_scholarships(tmp_db):
    """WP8: "VT News Survey and FERPA Release" ranked #10 for a student; it is an interview sign-up form."""
    from scholarmatch import db
    from scholarmatch.ingest import scam
    from scholarmatch.matching import hard_filter
    from scholarmatch.models import StudentProfile
    from scholarmatch.scrapers.runner import ingest
    form = _aw("f", "VT News Survey and FERPA Release",
               "(This application is a survey to express interest in being interviewed for a news story.)")
    real = _aw("r", "Survey Engineering Scholarship", "For students in the land surveying program.")
    assert scam.is_form(form) and not scam.is_form(real)
    ingest([form, real])
    rows, counts = hard_filter.sql_stage(StudentProfile(profile_id="x", state="VA", intended_schools=["vt"]), "2026-11-14")
    assert [r["scholarship"].name for r in rows] == ["Survey Engineering Scholarship"]
    assert counts == {"loan, reimbursement or form, not a scholarship": 1}


# ----------------------------------------------------------------------------- design review fixes (10 principles)
def test_verifier_prompt_tries_to_disprove_and_hides_the_source_of_claims():
    from scholarmatch.agents.workers import VERIFIER_SYSTEM, _DATA_RULE
    assert _DATA_RULE in VERIFIER_SYSTEM
    assert "another agent" not in VERIFIER_SYSTEM.lower()                 # no hint that a peer wrote the claims
    assert "strongest evidence against it" in VERIFIER_SYSTEM and "counter_quote" in VERIFIER_SYSTEM
    # live run 2026-11-18: the Verifier rejected "rising junior" claims for a sophomore
    assert "a current sophomore is a rising junior" in VERIFIER_SYSTEM


def test_verifier_runs_on_a_different_model_by_default(monkeypatch):
    from scholarmatch import config
    monkeypatch.delenv("SM_MODEL_VERIFIER", raising=False)
    monkeypatch.delenv("SM_MODEL_SCORER", raising=False)
    assert config.model_for("verifier") != config.model_for("scorer")
    monkeypatch.setenv("SM_MODEL_VERIFIER", "claude-opus-5-5")
    assert config.model_for("verifier") == "claude-opus-5-5"            # an explicit setting still wins


def test_drop_quote_must_be_long_grounded_and_state_a_requirement():
    from scholarmatch.agents.supervisor import drop_problem
    text = "4-H Alumni Scholarship. Applicants must be current members of a 4-H club. Open to high school seniors."
    assert drop_problem("Applicants must be current members of a 4-H club", text) == ""
    assert "does not state a requirement" in drop_problem("4-H Alumni Scholarship", text)
    assert "verbatim" in drop_problem("4-H club", text)                  # grounded, but too short to prove anything
    assert "verbatim" in drop_problem("Applicants must be members of the Grange", text)
    # live run 2026-11-18: a "who can apply" sentence written as a purpose statement still states a requirement
    purpose = ("was established to provide scholarship support for a current undergraduate student with demonstrated "
               "financial need, who plans to pursue a career as a medical physician.")
    assert drop_problem(purpose, purpose) == ""
    assert "does not state a requirement" in drop_problem("To provide support for the Program in Real Estate.",
                                                          "To provide support for the Program in Real Estate.")


def test_low_confidence_flag_shows_the_checkers_objections_in_plain_words():
    from scholarmatch.agents.supervisor import low_confidence_flag
    msg = low_confidence_flag([("leadership", "Club membership is not elected office.", True),
                               ("service", "The profile lists 120 food bank hours.", False)], "strong", "weak")
    assert "A checker disputed “leadership” (Club membership is not elected office)." in msg
    assert "A checker thinks you may meet “service” (The profile lists 120 food bank hours)." in msg
    assert ".." not in msg
    assert "rated the fit “weak”" in low_confidence_flag([], "strong", "weak")


def test_evidence_quote_must_be_long_enough_and_name_the_criterion():
    from scholarmatch.agents.supervisor import Supervisor, shares_word
    from scholarmatch.models import FitEvidence, ScoreJudgement
    assert shares_word("volunteer service", "demonstrated volunteering in the community")
    assert not shares_word("leadership", "Applicants must reside in Virginia")
    text = "Applicants must demonstrate leadership and community service. Applicants must reside in Virginia."
    def judged(quote, criterion="leadership"):
        return ScoreJudgement(fit="moderate", fit_evidence=[FitEvidence(criterion=criterion, scholarship_quote=quote,
                              student_evidence="", met=False)], essay_reuse="not_applicable", reusable_essay_title="",
                              strengths=[], gaps=[], summary="")
    probs = Supervisor._score_problems
    assert probs(judged("Applicants must demonstrate leadership"), text, "", set()) == []
    assert "at least" in probs(judged("leadership"), text, "", set())[0]
    assert "does not appear" in probs(judged("Applicants must reside in Virginia"), text, "", set())[0]



# ----------------------------------------------------------------------------- essays (live test 2026-11-18)
def test_essay_redaction_removes_name_and_local_places_but_not_ordinary_words():
    text = ("One nurse at West Charlotte High School took one extra minute. I live in Charlotte, Mecklenburg County. "
            "My high school counselor helped. - Test One. Priya wrote this.")
    out = redact_pii(text, ("Test One",), ("Mecklenburg", "Charlotte", "West Charlotte High School"))
    assert "Charlotte" not in out and "Mecklenburg" not in out and "[place]" in out
    assert "took one extra minute" in out and "One nurse" in out       # "one" is an ordinary word here
    assert "[name]" in out and "Test One" not in out                     # the full name still goes
    assert "high school counselor" in out                                # no stray "High"/"School" removal
    assert "[name] wrote" in redact_pii("Priya wrote this.", ("Priya Patel",))


def test_agents_see_essay_labels_and_the_app_restores_titles():
    from scholarmatch.models import Essay, StudentProfile
    p = StudentProfile(profile_id="x", display_name="Priya Patel",
                       essays=[Essay(title="Priya_robotics_essay.txt", text="...", themes=["teamwork"]),
                               Essay(title="why_cs.txt", text="...", themes=["security"])])
    view = p.redacted_view()
    assert [e["title"] for e in view["essay_themes"]] == ["Essay 1", "Essay 2"]
    assert "Priya" not in str(view)
    assert p.show_essay_titles("Adapt Essay 1; Essay 2 is a backup. Essay 3?") == (
        "Adapt \u201cPriya_robotics_essay.txt\u201d; \u201cwhy_cs.txt\u201d is a backup. Essay 3?")


def test_essay_themes_call_sends_neither_title_nor_local_places():
    from scholarmatch.agents.workers import essay_themes
    from scholarmatch.llm import LLM
    from scholarmatch.models import EssayThemes

    class Capture(LLM):
        name = "capture"
        sent = ""

        def _structured(self, role, system, user, schema):
            Capture.sent = user
            return EssayThemes(themes=["teamwork"]), 1, 1

    essay_themes(Capture(), "Priya_robotics_essay.txt", "At Blacksburg High School our robot curved.",
                 ("Priya Patel",), ("Montgomery", "Blacksburg", "Blacksburg High School"))
    assert "Priya" not in Capture.sent and "Blacksburg" not in Capture.sent and "robot curved" in Capture.sent


def test_offline_essay_themes_carry_no_name_or_place():
    """Offline themes are stored on the profile and later reach every agent through redacted_view (2026-11-18)."""
    from scholarmatch.agents.workers import essay_themes
    from scholarmatch.llm import OfflineLLM

    themes = essay_themes(OfflineLLM(), "Morgan_essay.txt",
                          "I am Morgan Webcheck from Arlington. Arlington tutoring taught Morgan patience and leadership.",
                          ("Morgan Webcheck",), ("Arlington", "Reston", "Yorktown High School"))
    assert themes and not {"morgan", "webcheck", "arlington", "name", "place"} & set(themes)
    assert "leadership" in themes
    contact = essay_themes(OfflineLLM(), "e.txt", "Write to morgan@example.org or call 540-555-0100 about leadership.")
    assert not {"email", "phone", "example"} & set(contact) and "leadership" in contact


def test_score_ties_break_on_requirements_met_then_chance():
    """rubric-7: equal scores no longer sort alphabetically."""
    from scholarmatch.matching import rubric
    from scholarmatch.models import HardCheck, MatchResult

    def res(name, passes, chance=0.25, amount=None, deadline="2027-01-15"):
        checks = [HardCheck(name="Enrollment", result="pass", detail="")] + \
                 [HardCheck(name=f"c{i}", result="pass", detail="") for i in range(passes)]
        return MatchResult(scholarship_key=name, name=name, url="", source="t", hard_checks=checks, match_score=82.5,
                           win_probability=chance, amount_value=amount, deadline=deadline, mode="heuristic")
    rows = [res("A few checks", 1), res("B more checks", 3), res("C higher chance", 1, chance=0.3),
            res("D amount", 1, amount=1000), res("E no deadline", 1, deadline=None)]
    order = [r.name for r in rubric.sort_results(rows, "Best overall match")]
    assert order == ["B more checks", "C higher chance", "D amount", "A few checks", "E no deadline"]


def test_graduate_program_awards_need_that_program():
    """rules-13: a Darla Moore MACC / MHR / MIB / MAEcon award is not open to every business graduate student, and a
    graduate student in "Business Administration" is in the MBA."""
    usc = dict(source="academicworks_usc", school="usc", geo_scope="sc", college_or_department="The Darla Moore School of Business")
    mba = _p(state="SC", level="graduate", current_school="usc", majors=["Business Administration"])
    macc = _p(state="SC", level="graduate", current_school="usc", majors=["Accounting"])
    def field(text, p, name="Fellowship"):
        return _checks(sch("x", name, text, **usc), p)["Field of study"].result
    assert field("Awarded to Master of Accountancy (“ MACC ”) students.", mba) == "fail"
    assert field("Awarded to Master of Accountancy (“ MACC ”) students.", macc) == "pass"
    assert field("Fellowship awarded to students in the MHR program.", mba) == "fail"
    assert field("Fellowship for a PhD Student in economics with financial need.", mba) == "fail"
    assert field("Graduate fellowships", mba, name="Darla Moore Fellowships - MIB") == "fail"
    assert field("MBA Fellowship awarded to an outstanding MBA student.", mba) == "pass"
    assert field("Awarded to incoming IMBA students.", mba) == "pass"          # an MBA program too
    assert field("Funds provided by various donors for unrestricted graduate fellowships.", mba) == "pass"
    # an undergraduate in Business Administration is unchanged: an accounting award is still a "Verify"
    ug = _p(state="SC", level="undergrad", class_year="junior", current_school="usc", majors=["Business Administration"])
    assert _checks(sch("a", "Acct", "For accounting majors.", **usc), ug)["Field of study"].result == "unknown"
    # a department after "graduate student in" still decides the field
    assert set(_ex("For a graduate student in the Department of Kinesiology.").majors) == {"kinesiology"}
    # "'80 MBA" in a donor's name is a class year, not a program
    assert "mba" not in _ex("J. Michael ('76, 80 MBA) and Stephanie McCabe Endowed Scholarship").majors


def test_vt_general_application_row(tmp_path):
    """The hand-entered VT General Scholarship Application: tied to VT, open to applicants and current students,
    and listed first under "Best overall match" (rules-14, rubric-8)."""
    from scholarmatch.matching import rubric
    from scholarmatch.models import MatchResult
    from scholarmatch.scrapers import manual
    rows = list(manual.load_csv(Path("manual_sources/vt_general_application.csv")))
    assert len(rows) == 1
    g = rows[0]
    assert g.school == "vt" and g.extra.get("aid_type") == "general_application" and g.deadline == "2027-01-22"
    assert set(extract_rules.extract(g).levels) == {"hs_senior", "undergrad"}
    applicant = _p(state="VA", level="hs_senior", intended_schools=["vt"])
    assert {c.result for c in _checks(g, applicant).values()} == {"pass"}
    assert _checks(g, _p(state="SC", level="undergrad", current_school="usc"))["Enrollment"].result == "fail"
    # a `school` value outside the three portals is ignored
    other = tmp_path / "x.csv"
    other.write_text("name,school\nSome Award,unc\n", encoding="utf-8")
    assert next(manual.load_csv(other)).school is None
    def res(name, score, general=False):
        return MatchResult(scholarship_key=name, name=name, url="", source="t", match_score=score,
                           general_application=general)
    order = [r.name for r in rubric.sort_results([res("Big", 90), res("General", 60, True)], "Best overall match")]
    assert order == ["General", "Big"]
    order = [r.name for r in rubric.sort_results([res("Big", 90), res("General", 60, True)], "Largest award")]
    assert order == ["Big", "General"]                          # other sorts keep their own order
