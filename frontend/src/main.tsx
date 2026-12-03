// Entry point. Demo mode (open /demo, or `npm run demo`) replays a recorded real run in the browser instead of calling
// the API (src/demo/), so the whole app can be shown without a wait. The mock has to be in place before the app's
// modules load, because the API client takes `fetch` when it is created. The recording is only downloaded in demo mode.
import { demoRequested } from "./demo/flag";

const boot = demoRequested() ? import("./demo/install").then((m) => m.install()) : Promise.resolve();
void boot.then(() => import("./app"));
