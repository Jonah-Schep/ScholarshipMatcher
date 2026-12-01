"""Run the whole web app with one command:  python -m scholarmatch.serve

Builds the React app in `frontend/` when it is missing or older than its sources (installing npm packages first when
they are missing or out of date), then starts the API, which also serves the built app, and opens the browser at
http://127.0.0.1:8000. One process, one port. For live-reload while editing the front end, use `npm run dev` instead.

Options: --no-build (serve the existing build as is), --no-browser, --port N (default SM_API_PORT or 8000)."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from . import config

# Inputs of `npm run build`: a change to any of them means the build in dist/ is stale.
BUILD_INPUTS = ("src", "public", "index.html", "package.json", "package-lock.json", "vite.config.ts",
                "tsconfig.json", "tsconfig.app.json", "tsconfig.node.json")


def _newest(paths: list[Path]) -> float:
    newest = 0.0
    for p in paths:
        if p.is_dir():
            newest = max([newest] + [f.stat().st_mtime for f in p.rglob("*") if f.is_file()])
        elif p.is_file():
            newest = max(newest, p.stat().st_mtime)
    return newest


def needs_install(frontend: Path) -> bool:
    """node_modules missing, or package-lock.json changed since the last install (npm writes
    node_modules/.package-lock.json on every install)."""
    marker = frontend / "node_modules" / ".package-lock.json"
    lock = frontend / "package-lock.json"
    return not marker.is_file() or (lock.is_file() and lock.stat().st_mtime > marker.stat().st_mtime)


def needs_build(frontend: Path, dist: Path) -> bool:
    index = dist / "index.html"
    return not index.is_file() or _newest([frontend / p for p in BUILD_INPUTS]) > index.stat().st_mtime


def build(frontend: Path, dist: Path) -> None:
    """Install and build when needed. Exits with a message if there is no usable build and npm is missing."""
    if not needs_install(frontend) and not needs_build(frontend, dist):
        print("Web app build is up to date.")
        return
    npm = shutil.which("npm")
    if not npm:
        if (dist / "index.html").is_file():
            print("npm not found: serving the existing (possibly outdated) build. Install Node.js to rebuild.")
            return
        sys.exit("The web app isn't built and npm was not found. Install Node.js (https://nodejs.org), then re-run.")
    if needs_install(frontend):
        print("Installing web app packages (npm install)...")
        subprocess.run([npm, "install"], cwd=frontend, check=True)
    print("Building the web app (npm run build)...")
    subprocess.run([npm, "run", "build"], cwd=frontend, check=True)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m scholarmatch.serve", description=__doc__.splitlines()[0])
    ap.add_argument("--no-build", action="store_true", help="serve the existing build without checking it")
    ap.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    ap.add_argument("--port", type=int, default=int(os.environ.get("SM_API_PORT", 8000)))
    args = ap.parse_args(argv)

    if not args.no_build:
        try:
            build(config.FRONTEND_DIR, config.WEB_DIST)
        except subprocess.CalledProcessError as e:
            sys.exit(f"Web app build failed ({e}). See the npm output above.")

    host = os.environ.get("SM_API_HOST", "127.0.0.1")
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{args.port}"
    print(f"ScholarMatch is starting at {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, [url]).start()

    import uvicorn
    uvicorn.run("scholarmatch.api.app:app", host=host, port=args.port)


if __name__ == "__main__":
    main()
