"""Load three made-up student profiles for presenting ScholarMatch. Every person here is invented.

    python scripts/load_demo_profiles.py            # add or replace demo-aaliyah, demo-marcus, demo-sofia
    python scripts/load_demo_profiles.py --remove   # take them out again (also erases their runs, saved items and chats)

Each profile shows a different side of the app (see `demo/README.md`):
- demo-aaliyah: NC high-school senior headed to ECU for nursing. Largest pool, county rules, first-generation and
  need-based awards, essay reuse. One essay is preloaded; `demo/essays/aaliyah_community_service.txt` is left for a
  live upload.
- demo-marcus: VA Virginia Tech junior in mechanical engineering with a Navy family. GPA thresholds that cut both
  ways, military and group-limited awards ("Verify" flags), minimum-amount and effort preferences.
- demo-sofia: SC high-school senior with a 3.95 GPA headed to USC. State programs (LIFE, Palmetto Fellows, HOPE),
  "None of these apply to me" (group-limited awards fail), no financial need (need-based awards drop out). No essay
  preloaded: upload `demo/essays/sofia_research_and_medicine.txt` live.

The preloaded essays carry hand-written themes, so loading needs no LLM provider. Essays uploaded in the app get
their themes from `workers.essay_themes` as usual.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scholarmatch import config, db  # noqa: E402
from scholarmatch.models import Essay, StudentProfile  # noqa: E402

ESSAYS = ROOT / "demo" / "essays"


def essay(file: str, themes: list[str]) -> Essay:
    return Essay(title=file, text=(ESSAYS / file).read_text(encoding="utf-8"), themes=themes)


PROFILES = [
    StudentProfile(
        profile_id="demo-aaliyah", display_name="Aaliyah Brooks (demo)",
        state="NC", county="Pitt County", city="Greenville", high_school="J.H. Rose High School",
        level="hs_senior", gpa=3.4, intended_schools=["ecu"], majors=["Nursing"],
        pell_eligible=True, financial_need=True, us_citizen_or_resident=True,
        gender="female", ethnicities=["Black / African American"], disability=False, first_generation=True,
        military_affiliation=False, affiliations=["HOSA (Future Health Professionals) member"], age=17,
        activities=["HOSA chapter vice president", "Certified nursing assistant, weekend shifts at a nursing home",
                    "Food pantry volunteer and evening-shift organizer (4 years)", "Church youth group"],
        interests=["Cardiac nursing", "Health care access in rural eastern North Carolina", "Nutrition"],
        awards_won=["CNA certification", "HOSA regional competition, 2nd place (medical terminology)"],
        essays=[essay("aaliyah_first_in_my_family.txt",
                      ["first-generation college student", "nursing career goal", "caring for a family member",
                       "work experience as a CNA", "financial need", "rural health care"])],
        max_effort_hours=8,
    ),
    StudentProfile(
        profile_id="demo-marcus", display_name="Marcus Hale (demo)",
        state="VA", county="", city="Norfolk", high_school="",
        level="undergrad", class_year="junior", gpa=3.1, current_school="vt", majors=["Mechanical Engineering"],
        pell_eligible=False, financial_need=True, us_citizen_or_resident=True,
        gender="male", ethnicities=["White"], disability=False, first_generation=False,
        military_affiliation=True, affiliations=["Child of a U.S. Navy veteran", "Formula SAE team member"], age=20,
        activities=["Formula SAE, suspension subsystem lead", "Statics tutor at the engineering learning center",
                    "Part-time job, 12 hrs/week"],
        interests=["Sustainable transportation", "Vehicle design", "Undergraduate research"],
        awards_won=["Dean's List (3 semesters)"],
        essays=[essay("marcus_engineering_leadership.txt",
                      ["military family", "engineering design team leadership", "tutoring and mentoring",
                       "sustainable transportation", "learning from failure"])],
        min_award=1000, max_effort_hours=6,
    ),
    StudentProfile(
        profile_id="demo-sofia", display_name="Sofia Ramirez (demo)",
        state="SC", county="Lexington County", city="Lexington", high_school="Lexington High School",
        level="hs_senior", gpa=3.95, intended_schools=["usc"], majors=["Biology"],
        pell_eligible=False, financial_need=False, us_citizen_or_resident=True,
        gender="female", ethnicities=["Hispanic / Latino"], disability=False, first_generation=False,
        military_affiliation=False, no_special_affiliations=True, age=17,
        activities=["Summer research program in microbiology", "Volunteer medical interpreter at a free clinic",
                    "Science Olympiad captain", "Translator for the family landscaping business"],
        interests=["Medicine", "Infectious disease research", "Health care for Spanish-speaking families"],
        awards_won=["State science fair, 1st place in microbiology", "AP Scholar with Distinction"],
    ),
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--remove", action="store_true", help="delete the demo profiles instead of loading them")
    a = ap.parse_args(argv)
    for p in PROFILES:
        if a.remove:
            db.delete_profile(p.profile_id)
            print(f"removed {p.profile_id}")
        else:
            db.save_profile(p)
            print(f"saved {p.profile_id}: {p.display_name}")
    print(f"database: {config.DB_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
