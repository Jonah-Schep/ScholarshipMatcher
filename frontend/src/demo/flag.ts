// Whether this browser tab is in demo mode. Opening /demo turns it on (for this tab only: sessionStorage), "Exit demo"
// turns it off. Kept apart from the rest of src/demo/ so the app's entry point can check it without loading the
// recording.
export const DEMO_FLAG = "scholarmatch.demo.on";

/** True when this tab should run the demo; also handles arriving at /demo. */
export function demoRequested(): boolean {
  if (import.meta.env.MODE === "demo") return true; // `npm run demo`
  try {
    if (window.location.pathname === "/demo" || window.location.pathname === "/demo/") {
      sessionStorage.setItem(DEMO_FLAG, "1");
      window.history.replaceState(null, "", "/");
    }
    return sessionStorage.getItem(DEMO_FLAG) === "1";
  } catch {
    return false; // storage blocked: no demo
  }
}
