"""Create made-up test students, five per college (VT, USC, ECU), through the running API.

The profiles vary on purpose: different levels, home states, majors and finances, and some fields left empty.
Per college, two students have essays and one of those two has two unrelated essays.

Start the app first (`python -m scholarmatch.serve` or `python -m scholarmatch.api`), then:
    python scripts/seed_test_profiles.py [--base http://127.0.0.1:8000] [--replace] [--dry-run]

Existing profiles with the same id are skipped unless `--replace` is given. Essay uploads use the configured AI
provider for themes (one call per essay, redacted as usual); with no provider the themes come from the rules path.
All names, schools and stories here are invented.
"""
from __future__ import annotations

import argparse
import sys

import httpx

# ----------------------------------------------------------------------------- essays (invented)
ESSAY_GRANDMOTHER = """When my grandmother moved in with us after her stroke, I became the person who knew where her pills
were, which days she had physical therapy and how to get her wheelchair over the lip of our front door. I was fifteen.
At first I resented it. I missed practices and stopped going to friends' houses after school. But over two years I
learned to read her moods, to translate what the doctors said into words she trusted, and to keep a calendar for a
whole household. I started volunteering at the rehab center where she did therapy, pushing carts and talking to
patients who had nobody visiting them. That is where I decided I want to be a nurse. I want to be the person in the
room who notices when a patient is scared and explains what is happening in plain words. Caring for her taught me
patience, organisation and how to stay calm when something goes wrong. It also taught me that care is a skill, not
only a feeling, and I want to train to do it well."""

ESSAY_ROBOTICS = """Our robotics team had one week before the regional competition when our drivetrain motor burned out.
We had no budget left. I spent three nights in the shop with two teammates taking apart an old lawn mower that a
neighbour had given us, and we rebuilt the gearbox around its motor. It was heavier than the original and the robot
leaned when it turned, so I rewrote the drive code to correct for it using the gyro. We placed fourth, which was the
best our school had ever done. What I remember most is not the placing but the way the team changed. Freshmen who had
only watched before started asking to help with wiring. I began running Saturday sessions to teach them how to solder
and read a schematic. I want to study computer engineering because I love the moment when hardware and code finally
agree, and because I have seen how a small team with almost nothing can build something that works."""

ESSAY_FARM = """I grew up on a sixty-acre tobacco and sweet potato farm that my family has worked for three generations.
When tobacco prices fell, my father started experimenting with cover crops and drip irrigation to cut costs, and I kept
the records: rainfall, soil tests, yields by field. By my junior year of high school I had five years of data and could
show that the fields with winter rye held moisture better through the August dry spells. I presented that at our county
extension office, and two neighbouring farms tried it the next season. I study agricultural science so I can help small
farms like ours stay in business with better data and lower costs. Farming taught me to work before sunrise, to accept
that weather does not care about plans, and to keep careful records even when nobody asks."""

ESSAY_ULTRAMARATHON = """Last spring I finished my first fifty-kilometre trail race, in the rain, nine hours after the
start and forty minutes before the cutoff. I had trained for eight months, mostly before dawn because I work afternoons
at a grocery store. At kilometre thirty-five I sat on a rock and seriously considered quitting. What kept me going was
a plan I had written months earlier: walk the hills, eat every forty minutes, never make a decision while climbing.
Endurance running taught me that big goals are mostly a long list of small, boring decisions made correctly. I use the
same approach in my coursework, breaking a semester into weekly targets and tracking them in a notebook."""

ESSAY_IMMIGRATION = """My parents came to the United States from El Salvador when I was four. Neither of them finished
high school, and from the time I was nine I translated at parent-teacher conferences, doctor's appointments and the
bank. I learned early how much a form can decide about a family's life, and how confusing those forms are when nobody
explains them. In high school I started a peer tutoring group for English learners and helped six families complete
their financial aid applications. I will be the first person in my family to attend college. I plan to study public
policy because I want to make government services easier to use for families like mine, and I want my younger
brothers to see that the path is possible."""

ESSAY_RESEARCH = """In my second year I joined a lab studying how oyster reefs recover after hurricanes. My job started
as washing sample jars and turned into running water-quality sensors at six sites along the coast. When one sensor kept
giving impossible salinity readings, I traced the problem to biofouling and designed a cheap copper mesh guard that cut
cleaning trips in half. That small fix let the lab collect a full season of continuous data for the first time. I
presented the results at the state undergraduate research symposium. I want to go on to graduate study in marine
science and work on coastal restoration that protects both ecosystems and the fishing towns that depend on them."""

ESSAY_GAMEDESIGN = """I design board games. My first one, about running a food truck, was terrible: the rules took
forty minutes to explain and one strategy always won. I playtested it with my family twenty-two times, cut half the
rules and rebuilt the scoring. The fifth version is now played every Friday at our campus game club, and the local
library asked me to run a design workshop for teenagers. Designing games taught me to listen when people are
frustrated, to test ideas quickly and to throw away work I am proud of when it does not serve the player."""

ESSAY_MUSIC = """I have played trumpet since sixth grade, and for the last three years I have taught free lessons to
middle school students whose schools cut their band programs. It started with one student in my garage and grew to
eleven, so we moved to the community center on Saturday mornings. I collect donated instruments, repair the ones I can
and ask local shops for the rest. Teaching made me a better player, because explaining breath support to an
eleven-year-old forces you to understand it yourself. Two of my students made all-county band this year. Music gave me
a place to belong when my family moved four times in five years, and I want to give that same place to other kids."""

ESSAY_BIKESHOP = """For two years I have worked at a used bicycle shop near campus. Most of our customers are students
and restaurant workers who need a bike to get to class or a shift, and many cannot afford a new one. The owner taught
me to true a wheel, rebuild a hub and, more importantly, to tell a customer honestly when a repair costs more than the
bike is worth. Last year I started a program where students donate abandoned bikes at the end of the semester; we fix
them over the summer and sell them in August for thirty dollars each. We sold ninety bikes this fall. The job taught
me to diagnose a problem before reaching for a tool, and that a fair price can matter as much as a good repair."""

# ----------------------------------------------------------------------------- profiles (invented)
# Each entry: (profile_id, ProfileIn fields, [(essay file name, essay text), ...]). Fields left out take the
# StudentProfile defaults (state VA, citizen yes, every other yes/no unanswered).
PROFILES: list[tuple[str, dict, list[tuple[str, str]]]] = [
    # ---------------- Virginia Tech
    ("vt-priya", dict(
        display_name="Priya Raman", state="VA", county="Loudoun", city="Ashburn", high_school="Briar Creek High",
        level="hs_senior", gpa=3.92, intended_schools=["vt"], majors=["Computer Engineering"],
        pell_eligible=False, financial_need=False, gender="female", ethnicities=["Asian"], first_generation=False,
        age=17, activities=["Robotics team captain", "Saturday soldering workshops for freshmen", "Math league"],
        interests=["Embedded systems", "Robotics"], awards_won=["Regional robotics 4th place", "AP Scholar"],
        min_award=500, max_effort_hours=8), [("priya_robotics.txt", ESSAY_ROBOTICS)]),
    ("vt-caleb", dict(
        display_name="Caleb Whitt", state="VA", city="Blacksburg", level="undergrad", class_year="sophomore",
        gpa=2.85, current_school="vt", majors=["Agricultural Science"], pell_eligible=True, financial_need=True,
        first_generation=True, affiliations=["4-H member"],
        activities=["Family farm records and soil testing", "4-H livestock club", "Grocery store job"],
        interests=["Sustainable farming", "Trail running"], no_essay_only=True), [
        ("caleb_farm.txt", ESSAY_FARM), ("caleb_trail_race.txt", ESSAY_ULTRAMARATHON)]),
    ("vt-jordan", dict(  # mostly empty: level and school only, citizenship unanswered
        display_name="Jordan", level="hs_senior", intended_schools=["vt"], us_citizen_or_resident=None), []),
    ("vt-elena", dict(
        display_name="Elena Morozova", state="XX", level="graduate", gpa=3.7, current_school="vt",
        majors=["Veterinary Medicine"], financial_need=True, us_citizen_or_resident=False, gender="female",
        age=25, activities=["Shelter medicine volunteer"], interests=["Animal welfare", "Public health"],
        no_special_affiliations=True), []),
    ("vt-devon", dict(
        display_name="Devon Carter", state="VA", county="Henrico", level="undergrad", class_year="senior",
        gpa=3.4, current_school="vt", majors=["Finance", "Economics"], military_affiliation=True,
        affiliations=["Corps of Cadets"], ethnicities=["Black or African American"], gender="male",
        activities=["Corps of Cadets", "Student-managed investment fund"], min_award=2000), []),

    # ---------------- University of South Carolina
    ("usc-maria", dict(
        display_name="Maria Hernández", state="SC", county="Greenville", city="Greer", high_school="Lakeview High",
        level="hs_senior", gpa=3.65, intended_schools=["usc", "ecu"], majors=["Public Policy", "Political Science"],
        pell_eligible=True, financial_need=True, first_generation=True, gender="female",
        ethnicities=["Hispanic or Latino"],
        activities=["Peer tutoring for English learners", "Helped six families with financial aid forms"],
        interests=["Government services", "Immigration"], awards_won=["Rotary Youth Leadership"]),
        [("maria_family.txt", ESSAY_IMMIGRATION)]),
    ("usc-tyler", dict(
        display_name="Tyler Boone", state="SC", level="undergrad", class_year="junior", gpa=3.1,
        current_school="usc", majors=["Marine Science"], financial_need=False, age=21,
        activities=["Coastal ecology lab: water-quality sensors", "Campus game club"],
        interests=["Coastal restoration", "Board game design"],
        awards_won=["Undergraduate research symposium presenter"]), [
        ("tyler_oyster_research.txt", ESSAY_RESEARCH), ("tyler_board_games.txt", ESSAY_GAMEDESIGN)]),
    ("usc-aisha", dict(
        display_name="Aisha Bello", state="NC", level="undergrad", class_year="freshman", gpa=3.95,
        current_school="usc", majors=["Nursing"], gender="female", disability=True,
        interests=["Pediatric care"]), []),
    ("usc-sam", dict(  # almost empty: no name, state, GPA or major; citizenship unanswered
        level="undergrad", current_school="usc", us_citizen_or_resident=None), []),
    ("usc-robert", dict(
        display_name="Robert Lyle", state="SC", county="Richland", level="graduate", gpa=3.3,
        current_school="usc", majors=["Business Administration"], military_affiliation=True, age=31,
        affiliations=["U.S. Army veteran"], financial_need=True,
        activities=["Tutors other veterans in statistics", "Part-time job"], max_effort_hours=3), []),

    # ---------------- East Carolina University
    ("ecu-hannah", dict(
        display_name="Hannah Price", state="NC", county="Pitt", city="Greenville", high_school="Riverside High",
        level="hs_senior", gpa=3.45, intended_schools=["ecu"], majors=["Nursing"], pell_eligible=True,
        financial_need=True, first_generation=True, gender="female", age=18,
        activities=["Rehab center volunteer", "Caregiver for grandmother"], interests=["Nursing", "Geriatrics"],
        no_special_affiliations=True), [("hannah_grandmother.txt", ESSAY_GRANDMOTHER)]),
    ("ecu-marcus", dict(
        display_name="Marcus Lee", state="NC", level="undergrad", class_year="sophomore", gpa=2.6,
        current_school="ecu", majors=["Music Education"], financial_need=True, gender="male",
        ethnicities=["Black or African American"],
        activities=["Free trumpet lessons for middle schoolers", "Marching band", "Bicycle shop job"],
        interests=["Music education", "Bicycle repair"]), [
        ("marcus_trumpet.txt", ESSAY_MUSIC), ("marcus_bike_shop.txt", ESSAY_BIKESHOP)]),
    ("ecu-olivia", dict(
        display_name="Olivia Chen", state="VA", level="undergrad", class_year="senior", gpa=3.8,
        current_school="ecu", majors=["Biology"], financial_need=False, pell_eligible=False,
        activities=["Undergraduate teaching assistant"], awards_won=["Chancellor's List"], min_award=1000), []),
    ("ecu-kai", dict(  # mostly empty: school only, citizenship unanswered
        display_name="Kai", state="NC", level="hs_senior", intended_schools=["ecu"], us_citizen_or_resident=None),
        []),
    ("ecu-derrick", dict(
        display_name="Derrick Owens", state="SC", level="graduate", current_school="ecu",
        majors=["Physical Therapy"], age=27, military_affiliation=False, financial_need=True,
        interests=["Sports medicine"]), []),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--replace", action="store_true", help="Delete and recreate profiles that already exist.")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    with httpx.Client(base_url=args.base, timeout=900) as http:
        existing = {p if isinstance(p, str) else p.get("profile_id")
                    for p in http.get("/api/profiles").raise_for_status().json()}
        for pid, fields, essays in PROFILES:
            if pid in existing and not args.replace:
                print(f"skip   {pid} (exists; --replace to recreate)")
                continue
            if args.dry_run:
                print(f"would  {pid}: {len(essays)} essay(s)")
                continue
            if pid in existing:
                http.delete(f"/api/profiles/{pid}").raise_for_status()
            http.put(f"/api/profiles/{pid}", json=fields).raise_for_status()
            for name, text in essays:
                r = http.post(f"/api/profiles/{pid}/essays", files=[("files", (name, text.encode(), "text/plain"))])
                r.raise_for_status()
                for w in r.json().get("warnings", []):
                    print(f"       {pid}: {w}")
            print(f"made   {pid}: {len(essays)} essay(s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
