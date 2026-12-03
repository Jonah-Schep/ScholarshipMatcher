// Whether this browser tab is in demo mode. Opening /demo turns it on (for this tab only: sessionStorage), "Exit demo"
// turns it off. Kept apart from the rest of src/demo/ so the app's entry point can check it without loading the
// recording.
export const DEMO_FLAG = "scholarmatch.demo.on";
export const AUTOPLAY = "scholarmatch.demo.autoplay"; // /demo/play: start the demo and play it by itself

/** True when this tab should run the demo; also handles arriving at /demo. */
export function demoRequested(): boolean {
  if (import.meta.env.MODE === "demo") return true; // `npm run demo`
  try {
    const path = window.location.pathname.replace(/\/$/, "");
    if (path === "/demo" || path === "/demo/play") {
      sessionStorage.setItem(DEMO_FLAG, "1");
      if (path === "/demo/play") {
        sessionStorage.setItem(AUTOPLAY, "1");
        // A fresh start: forget any earlier demo in this tab.
        for (const k of Object.keys(sessionStorage)) if (k === "scholarmatch.demo" || k.startsWith("scholarmatch.job.")) sessionStorage.removeItem(k);
      }
      window.history.replaceState(null, "", "/");
    }
    return sessionStorage.getItem(DEMO_FLAG) === "1";
  } catch {
    return false; // storage blocked: no demo
  }
}
