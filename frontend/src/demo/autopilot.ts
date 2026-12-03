// The demo's autopilot: plays a student's whole visit by driving the app's own pages, with a visible cursor, so an
// audience can watch without anyone touching the keyboard. Profile → essay → match run (agents in the drawer) →
// "Why this match" → a question to the advisor and its answer. Everything goes through the real UI: clicks, typed
// characters and form events, never shortcuts into React state.
import { REC } from "./recording";
import { AUTOPLAY, DEMO_FLAG } from "./flag";
import { getState, update } from "./store";

const PID = "maya";
const QUESTION = "What should I do first?"; // one of the advisor's suggested questions, recorded live

// --- State the presenter bar shows -------------------------------------------------------------------------------

let playing = false;
let caption = "";
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());
export const autopilot = {
  subscribe(l: () => void) {
    listeners.add(l);
    return () => void listeners.delete(l);
  },
  snapshot: () => `${playing ? 1 : 0}|${caption}`,
  get playing() {
    return playing;
  },
  get caption() {
    return caption;
  },
};

class Stopped extends Error {}
let stopRequested = false;
const check = () => {
  if (stopRequested) throw new Stopped();
};
function say(text: string) {
  caption = text;
  emit();
}

// --- A visible cursor -------------------------------------------------------------------------------------------

function cursor(): HTMLElement {
  let el = document.getElementById("demo-cursor");
  if (!el) {
    el = document.createElement("div");
    el.id = "demo-cursor";
    el.setAttribute("aria-hidden", "true");
    el.style.left = `${window.innerWidth / 2}px`;
    el.style.top = `${window.innerHeight / 2}px`;
    document.body.append(el);
  }
  return el;
}

export const sleep = async (ms: number) => {
  check();
  await new Promise((r) => window.setTimeout(r, ms));
  check();
};

/** Wait until `find` returns something (polling the page), or give up after `ms`. */
async function waitFor<T>(find: () => T | null | undefined, ms = 15000): Promise<T> {
  const until = Date.now() + ms;
  for (;;) {
    check();
    const hit = find();
    if (hit) return hit;
    if (Date.now() > until) throw new Error("The demo could not find the next step on the page.");
    await new Promise((r) => window.setTimeout(r, 120));
  }
}

async function moveTo(el: Element) {
  el.scrollIntoView({ block: "center", behavior: "smooth" });
  await sleep(450);
  const r = el.getBoundingClientRect();
  const c = cursor();
  c.classList.add("shown");
  c.style.left = `${r.left + Math.min(r.width / 2, 40)}px`;
  c.style.top = `${r.top + r.height / 2}px`;
  await sleep(650);
}

async function click(el: HTMLElement) {
  await moveTo(el);
  const c = cursor();
  c.classList.add("press");
  await sleep(160);
  c.classList.remove("press");
  el.click();
  await sleep(250);
}

// --- Filling in fields like a person ------------------------------------------------------------------------------

type Field = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;

function setValue(el: Field, value: string) {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el) as object, "value")?.set?.call(el, value);
  el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? "change" : "input", { bubbles: true }));
}

/** The control in the form field whose label starts with `label`. */
function control(label: string): Field | null {
  for (const f of document.querySelectorAll<HTMLElement>("form .field")) {
    const text = f.querySelector(":scope > span, :scope > label, :scope > legend")?.textContent ?? "";
    if (text.startsWith(label)) return f.querySelector("input, select, textarea");
  }
  return null;
}

async function typeInto(el: Field, text: string, fast = false) {
  await moveTo(el);
  el.focus();
  if (el instanceof HTMLSelectElement || (el instanceof HTMLInputElement && el.type === "number")) {
    setValue(el, text);
    await sleep(250);
    return;
  }
  const delay = fast || text.length > 60 ? 9 : 45;
  for (let i = 1; i <= text.length; i++) {
    setValue(el, text.slice(0, i));
    await sleep(delay);
  }
  await sleep(200);
}

async function type(label: string, text: string, fast = false) {
  const el = control(label);
  if (el && text) await typeInto(el, text, fast);
}

const tri = (v: boolean | null | undefined) => (v == null ? "" : v ? "yes" : "no");
const checkbox = (pred: (text: string) => boolean) =>
  [...document.querySelectorAll<HTMLLabelElement>("form label.check")]
    .find((l) => pred(l.textContent?.trim() ?? ""))
    ?.querySelector<HTMLInputElement>("input");

/** Type the sample student into the profile form. `fast` for the presenter's one-click button. */
export async function fillProfile(fast = false) {
  const p = REC.profile.profile;
  await type("Name", p.display_name ?? "", fast);
  await type("I am a", p.level ?? "hs_senior");
  await type("County", p.county ?? "", fast);
  await type("City", p.city ?? "", fast);
  await type("High school", p.high_school ?? "", fast);
  await type("Unweighted GPA", String(p.gpa ?? ""));
  for (const k of p.intended_schools ?? []) {
    const box = checkbox((t) => t === REC.meta.schools[k]);
    if (box && !box.checked) await click(box);
  }
  await type("Major(s)", (p.majors ?? []).join(", "), fast);
  await type("Financial need", tri(p.financial_need));
  await type("Clubs, sports", (p.activities ?? []).join("\n"), fast);
  await type("Interests and career", (p.interests ?? []).join("\n"), fast);
  await type("Scholarships / honors", (p.awards_won ?? []).join("\n"), fast);
  const more = document.querySelector<HTMLDetailsElement>("form details");
  if (more && !more.open) await click(more.querySelector("summary")!);
  await type("Gender", p.gender ?? "");
  await type("First-generation", tri(p.first_generation));
  await type("Age", String(p.age ?? ""));
  const none = checkbox((t) => t.startsWith("None of these apply"));
  if (none && none.checked !== !!p.no_special_affiliations) await click(none);
}

/** Upload the sample essay through the page's own file input. */
export async function attachEssay() {
  const input = await waitFor(() => document.querySelector<HTMLInputElement>('input[type=file][aria-label="Add essays"]'));
  await moveTo(input);
  const dt = new DataTransfer();
  dt.items.add(new File([REC.sample_essay.text], REC.sample_essay.title, { type: "text/plain" }));
  input.files = dt.files;
  input.dispatchEvent(new Event("change", { bubbles: true }));
}

/** Navigate the app's router from outside it, as a nav link would. */
export function go(path: string) {
  window.history.pushState(null, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

const byText = (selector: string, text: string) =>
  [...document.querySelectorAll<HTMLElement>(selector)].find((e) => e.textContent?.trim().startsWith(text));

// --- The story -------------------------------------------------------------------------------------------------

async function story() {
  const first = REC.profile.profile.display_name?.split(" ")[0] ?? "The student";

  say(`${first} opens ScholarMatch and creates a profile.`);
  const name = await waitFor(() => document.querySelector<HTMLInputElement>('input[placeholder^="e.g."]'));
  await sleep(1200);
  await typeInto(name, PID);
  await click(await waitFor(() => byText("form button", "Create profile")));

  say(`${first} fills in the profile: school, GPA, major, activities. Name and location never go to the AI.`);
  await waitFor(() => control("Name"));
  await sleep(800);
  await fillProfile();
  await sleep(600);
  await click(await waitFor(() => byText("form button", "Save profile")));

  say(`${first} adds an essay written for another application. The AI reads it once for themes.`);
  await waitFor(() => (window.location.pathname.endsWith("/matches") ? true : null));
  await sleep(1200);
  await click(await waitFor(() => byText(".nav a", "Profile")));
  await attachEssay();
  await waitFor(() => document.querySelector(".essays li"), 20000);
  await moveTo(document.querySelector(".essays li")!);
  await sleep(2500);

  say("Rules check all 2,501 listings first; only real candidates go to the AI agents.");
  await click(await waitFor(() => byText(".nav a", "Matches")));
  await click(await waitFor(() => byText(".hero-actions button", "Find my scholarships")));
  say("Four agents review each shortlisted scholarship; the supervisor checks every quote they give.");
  cursor().classList.remove("shown");
  await waitFor(() => (getState().finished.includes(PID) && document.querySelector(".cards") ? true : null), 30 * 60 * 1000);
  await sleep(1500);

  say("Every match explains itself: evidence from the listing and the profile, and what still needs checking.");
  const why = await waitFor(() => document.querySelector<HTMLElement>(".cards details summary"));
  await click(why);
  await sleep(5000);

  say(`${first} asks the advisor what to do first.`);
  await click(await waitFor(() => byText("a.button", "Open advisor")));
  const key = Object.keys(REC.chat)[0];
  const pick = await waitFor(() => document.querySelector<HTMLSelectElement>("main label.field select"));
  if (key && pick.value !== key) {
    await typeInto(pick, key);
    await waitFor(() => (decodeURIComponent(window.location.pathname).endsWith(key) ? true : null));
  }
  const box = await waitFor(() => document.querySelector<HTMLInputElement>('input[aria-label="Your question"]'));
  await sleep(800);
  await typeInto(box, QUESTION);
  await click(await waitFor(() => byText(".chat-input button", "Ask")));
  say("The advisor answers from the listing and the match analysis, not from guesses.");
  const answer = await waitFor(() => document.querySelector(".bubble.assistant:not(.muted)"), 20000);
  cursor().classList.remove("shown");
  answer.scrollIntoView({ block: "start", behavior: "smooth" });
  await sleep(1500);
  say(`That's the whole visit: ${first} has a ranked list, the reasons behind it, and a next step.`);
}

/** Play the story now (the app must be showing the start page with a fresh demo). */
export async function play() {
  if (playing) return;
  playing = true;
  stopRequested = false;
  emit();
  try {
    await story();
  } catch (e) {
    if (!(e instanceof Stopped)) say(e instanceof Error ? e.message : String(e));
    else say("");
  } finally {
    playing = false;
    cursor().classList.remove("shown");
    emit();
    const last = caption;
    window.setTimeout(() => caption === last && !playing && say(""), 20000); // leave the closing line up a while
  }
}

/** Run one helper for the presenter (e.g. "Fill in sample student"), hiding the cursor afterwards. */
export async function manual(task: () => Promise<void>) {
  if (playing) return;
  stopRequested = false;
  try {
    await task();
  } catch {
    /* the page changed under it: nothing to do */
  } finally {
    cursor().classList.remove("shown");
  }
}

export function stop() {
  stopRequested = true;
  // A run that is replaying keeps going; pause it with the bar's Pause button if needed.
}

/** Start over with a fresh demo and play it: the page reloads, then the panel calls `resumeAutoplay`. */
export function playFromStart() {
  try {
    sessionStorage.setItem(AUTOPLAY, "1");
    sessionStorage.setItem(DEMO_FLAG, "1");
  } catch {
    /* without storage the reload would lose the request: play here instead */
    void play();
    return;
  }
  update({ profiles: {}, saved: {}, chat: {}, finished: [], clock: null, drawer: false });
  for (const k of Object.keys(sessionStorage)) if (k.startsWith("scholarmatch.job.")) sessionStorage.removeItem(k);
  window.location.assign("/");
}

/** After a reload requested by `playFromStart`, play once the start page is up. */
export function resumeAutoplay() {
  let wanted = false;
  try {
    wanted = sessionStorage.getItem(AUTOPLAY) === "1";
    sessionStorage.removeItem(AUTOPLAY);
  } catch {
    /* ignore */
  }
  if (wanted) void play();
}

