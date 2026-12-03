import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The API (python -m scholarmatch.api) listens on 127.0.0.1:8000. Proxying /api keeps the browser on one origin,
// so the dev server needs no CORS and the app never hard-codes the API address.
// If you change SM_API_PORT, change it here too.
const api = "http://127.0.0.1:8000";

export default defineConfig(({ mode }) =>
  mode === "demo"
    ? // Demo mode (`npm run demo`): a recorded run replayed in the browser, no API. Own port and output folder, so it
      // can run beside the real app and never replaces its build.
      {
        plugins: [react()],
        server: { port: 5174, strictPort: true },
        preview: { port: 5174 },
        build: { outDir: "dist-demo", chunkSizeWarningLimit: 3000 }, // the recording is ~1.4 MB of JSON
      }
    : {
        plugins: [react()],
        server: { port: 5173, strictPort: true, proxy: { "/api": { target: api, changeOrigin: false } } },
        // The demo's recorded run (~1.1 MB chunk) loads only when someone opens /demo.
        build: { chunkSizeWarningLimit: 1500 },
        preview: { port: 5173, proxy: { "/api": { target: api } } },
      },
);
