// Entry point. `npm run demo` builds in Vite's "demo" mode: a recorded real run is replayed in the browser instead of
// calling the API (src/demo/), so the whole app can be shown without a backend or a wait. The mock has to be in place
// before the app's modules load, because the API client takes `fetch` when it is created.
const boot = import.meta.env.MODE === "demo" ? import("./demo/install").then((m) => m.install()) : Promise.resolve();
void boot.then(() => import("./app"));
