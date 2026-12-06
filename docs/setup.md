# Setup and running: Windows, macOS, Linux

ScholarMatch runs the same way on all three systems. The only differences are how you install Python and Node.js,
how you call Python, and how you activate the virtual environment. Every command below is run from the project root
(the folder that holds `app.py`) unless it says otherwise.

## Windows: step by step for a new user

Follow these steps in order. Type each command into **PowerShell** (Start menu → type "PowerShell" → open
"Windows PowerShell") and press Enter after each one. You do not need an AI key: without one the app checks
scholarships with its rules only.

### First time only (about 10 minutes)

**1. Install Git, Python and Node.js.** Skip any you already have.

```powershell
winget install Git.Git
```

```powershell
winget install Python.Python.3.12
```

```powershell
winget install OpenJS.NodeJS.LTS
```

Then **close PowerShell and open a new window**, so Windows finds the new programs. Check that all three work:

```powershell
git --version
```

```powershell
py -3 --version
```

```powershell
node --version
```

`py -3 --version` must say 3.12 or newer. If it shows an older version, you have several versions of Python: type
`py -3.12` in place of `py -3` in step 4. `node --version` must say v20.19 or newer.

**2. Let PowerShell run the setup script.** Windows blocks scripts by default. This allows scripts on your own user
account only. Answer `Y` if it asks.

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

**3. Download the code** into a folder called `ScholarshipMatcher` in your home folder, and go into it:

```powershell
cd $HOME
```

```powershell
git clone https://github.com/Jonah-Schep/ScholarshipMatcher.git
```

```powershell
cd ScholarshipMatcher
```

Got the project as a **zip file** instead? Skip Git: right-click the zip → **Extract All…**, then in PowerShell
`cd` into the extracted folder (the one that holds `app.py`, `README.md` and `requirements.txt`), and go on with
step 4.

**4. Create a private Python environment and install the packages.** The last command takes a few minutes and
downloads about 500 MB.

```powershell
py -3 -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
python -m pip install -r requirements.txt
```

After `Activate.ps1`, the prompt starts with `(.venv)`. That means the environment is on.

**5. (Optional) Turn on the AI reviewers.** Skip this step to run with rules only. Otherwise make a settings file
and fill in your key (each setting is explained inside the file):

```powershell
Copy-Item .env.example .env
```

```powershell
notepad .env
```

**6. Load the sample scholarships** (77 real listings, no internet needed):

```powershell
python scripts/load_sample.py
```

It prints a line starting with `{'rows': 77`.

**7. Start the app:**

```powershell
python -m scholarmatch.serve
```

The first time, it installs the web app's packages and builds it (about a minute). Then your browser opens at
http://127.0.0.1:8000. Leave the PowerShell window open while you use the app. To stop it, click the PowerShell
window and press **Ctrl+C**.

### Every time after that

Open PowerShell and run:

```powershell
cd $HOME\ScholarshipMatcher
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
python -m scholarmatch.serve
```

### Getting a newer version

With the environment on (step 4's `Activate.ps1`), in the `ScholarshipMatcher` folder:

```powershell
git pull
```

```powershell
python -m pip install -r requirements.txt
```

Then start the app as usual; it rebuilds the web app by itself when the code changed.

If something goes wrong, see [Troubleshooting](#troubleshooting) at the end of this page. The sections below cover
every system in more detail, plus the other ways to run ScholarMatch.

## Requirements

| What | Version | Needed for |
|---|---|---|
| Python | **3.12 or newer** (tested on 3.12 and 3.14) | Everything: catalog, matching, Streamlit app, HTTP API, tests |
| Node.js (includes npm) | **20.19+ or 22.12+** (Vite 8's minimum; current LTS is fine) | Only the React web app (`python -m scholarmatch.serve`, `npm run dev`, `npm run demo`) |
| Git | any recent | Getting the code |
| Disk | about 650 MB | The venv with its packages (~520 MB) and `frontend/node_modules` (~100 MB) |
| AI provider key | optional | The agent pipeline. Without one the app runs in **rule-based mode**: every page works, eligibility and scores come from the rules. |

No database server, Docker or C compiler is needed: the catalog is a SQLite file under `data/`, and every Python
package installs from a prebuilt wheel. The Streamlit app needs Python only; Node.js is needed only to build or
develop the React web app.

## 1. Install Python and Node.js

**Windows**

- Python: install from [python.org](https://www.python.org/downloads/windows/) and tick **"Add python.exe to PATH"**,
  or run `winget install Python.Python.3.12`. The `py` launcher comes with it.
- Node.js: install the LTS from [nodejs.org](https://nodejs.org), or run `winget install OpenJS.NodeJS.LTS`.
- Open a **new** PowerShell window afterwards so the PATH change applies.

**macOS**

- Python: `brew install python@3.12` (Homebrew) or the installer from python.org. macOS's own `python3` may be older
  than 3.12; check with `python3 --version`.
- Node.js: `brew install node` or the installer from nodejs.org.

**Linux (Debian / Ubuntu)**

```bash
sudo apt install python3 python3-venv python3-pip
```

Ubuntu 24.04 and Debian 13 ship Python 3.12+. On older releases use the deadsnakes PPA, `pyenv` or `uv` to get 3.12.
For Node.js, the distro package is often too old for Vite 8: use [NodeSource](https://github.com/nodesource/distributions),
`nvm`, or the binaries from nodejs.org. Fedora: `sudo dnf install python3 nodejs`.

Check both:

```bash
python3 --version
```

```bash
node --version
```

(On Windows: `py --version` and `node --version`.)

## 2. Create a virtual environment and install the Python packages

A virtual environment (`.venv/`, already gitignored) keeps ScholarMatch's packages apart from the rest of your system.

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell refuses to run `Activate.ps1` ("running scripts is disabled on this system"), allow scripts for your
user once with `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or skip activation and call
`.venv\Scripts\python` directly instead of `python`. In Command Prompt (cmd.exe) activate with
`.venv\Scripts\activate.bat`.

**macOS and Linux**

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
```

While the environment is active, `python` means the venv's Python on every system, so the rest of this guide and the
README just say `python`. Without activating, use `.venv\Scripts\python` (Windows) or `.venv/bin/python`
(macOS/Linux) in its place. Open a new terminal → activate again.

## 3. Configure (optional)

Copy the example settings and fill in what you need:

```bash
cp .env.example .env
```

(Windows PowerShell: `Copy-Item .env.example .env`.)

With no key the app runs rule-based. To turn the agents on, set `ANTHROPIC_API_KEY`, or `SM_LLM_PROVIDER=openai_compat`
with `SM_OPENAI_BASE_URL`, `SM_OPENAI_API_KEY` and `SM_OPENAI_MODEL`. Every setting is described in `.env.example`.

## 4. Load a catalog

A fresh clone has no scholarships. Load the offline sample (77 real rows, no network):

```bash
python scripts/load_sample.py
```

To scrape the live sites instead, set `SCRAPER_CONTACT_EMAIL` in `.env` and see "Building the catalog" in the README.

## 5. Run it

Pick one front end. All of them read the same catalog in `data/`.

| Front end | Command | Open | Needs Node.js |
|---|---|---|---|
| React web app, one process | `python -m scholarmatch.serve` | http://127.0.0.1:8000 (opens by itself) | yes, the first time (it runs `npm install` and `npm run build` for you) |
| Streamlit app | `python -m streamlit run app.py --server.port 8517` | http://localhost:8517 | no |
| HTTP API only | `python -m scholarmatch.api` | http://127.0.0.1:8000/docs | no |
| Web app with live reload | API as above, then in a second terminal `cd frontend`, `npm install`, `npm run dev` | http://localhost:5173 | yes |
| Demo, no API or key | `cd frontend`, `npm install`, `npm run demo` | http://localhost:5174 | yes |

`python -m streamlit` works whether or not the venv's `Scripts`/`bin` folder is on PATH; plain `streamlit run app.py`
does the same thing once the venv is active. Stop any of them with Ctrl+C.

`python -m scholarmatch.serve` options: `--no-build` (serve the existing build as is), `--no-browser`, `--port N`.

## 6. Run the tests

```bash
python -m pytest -q
```

No network or key is needed. The suite should end with every test passing apart from the strict `xfail` entries
listed in `tests/test_regression.py`. To check the web app compiles:

```bash
cd frontend
npm install
npm run build
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `python: command not found` (macOS/Linux) | Activate the venv (`source .venv/bin/activate`), or use `python3` / `.venv/bin/python`. |
| `'python' is not recognized` or the Microsoft Store opens (Windows) | Use `py` to create the venv, then activate it. Or turn off the `python.exe` "App execution alias" in Settings → Apps → Advanced app settings. |
| `No module named venv` / `ensurepip is not available` (Debian/Ubuntu) | `sudo apt install python3-venv` (or `python3.12-venv`). |
| `error: externally-managed-environment` on `pip install` (Linux, Homebrew) | You are installing into the system Python. Create and activate the venv first (step 2). |
| `ModuleNotFoundError: No module named 'scholarmatch'` | Run commands from the project root, not from `scripts/` or `frontend/`. |
| `The web app isn't built and npm was not found` | Install Node.js (step 1), open a new terminal, re-run. The Streamlit app works without Node. |
| npm or Vite says the Node.js version is unsupported | Install Node.js 20.19+ or 22.12+. |
| `address already in use` / port 8000, 8517 or 5173 busy | Another copy is running. Stop it, or use `--port N` (serve), `--server.port N` (Streamlit), `SM_API_PORT=N` (API; change `frontend/vite.config.ts` too). |
| `UnicodeEncodeError` when piping script output to a file (Windows) | Set `PYTHONUTF8=1` for that terminal (`$env:PYTHONUTF8 = "1"` in PowerShell). |
| The app shows no scholarships | No catalog yet: run `python scripts/load_sample.py`. |
| Activation does nothing in Git Bash (Windows) | Use `source .venv/Scripts/activate`. |
