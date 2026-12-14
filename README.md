# Ripple
Explore how a person might interact with a physical environment through simulated video. Results are hypotheses and cannot guarantee safety.

## Investigation workspace

Start with the supplied empty Indian home or upload a PNG, JPEG or WebP. Edit the person description. Live sends the scene, profile and simulation media to Reactor and Gemini and consumes credits. Mock uses local still-video fixtures. Run Simulation creates four independent investigations. Inspect any step or select a report timestamp to play the clip. Use Print / Save PDF or JSON for export.

Open [the saved demo](http://127.0.0.1:5173/?replay=demo-dec13) or choose History → Saved demo → Replay. Pick 10, 30 or 75 seconds. Replay uses only local media, ordered events and the stored report. Partial means some objectives were inconclusive or failed. Inspect Accessibility step 3 for the reviewed shelf reach. Stop halts local work. Accepted remote jobs may still finish and incur charges. Resume polls known IDs and can spend credits on new steps. New run leaves earlier investigations intact.

Use a single backend process bound to loopback. Keep outputs private. Back up the SQLite database and media together after stopping the server. The default depth is 8 per branch with up to 3 retries and 4 concurrent jobs. MAX_TOTAL_SIMULATIONS=0 disables a fixed run-wide cap. The exact old 3/2/12/1 template is upgraded in memory. Explicit process variables take precedence. MOCK_MODE=true disables live requests.

### Exploring a new investigation

Gemini chooses 10–15 seconds per new clip. The demo opens one additional path from the first safe Daily Routine checkpoint. The parent tries to answer the phone while the child tries to sit on the sofa and watch TV. Each path has one artifact retry across its history. The child has at most three steps including its retry. Select a path heading to see why it opened and jump to the parent observation.

Amber indicates a possible obstacle. Red indicates visible difficulty in the simulation. A separate artifact label flags rendering errors. A person passing through a chair is a video error. Independent evidence that the chair occupies the route can still support a suggestion to check that area.

In Report, select a numbered box to read the suggestion. Live can use Nano Banana 2 to illustrate supported changes and Gemini to check the result. A verified preview offers **Test improved room** for selected original goals. This creates a separate run without side paths. Results are comparisons of generated clips and cannot establish real-world safety. Live runs, resumes, image generation and live retests consume credits. Mock uses a test marker, synthetic labels and an unchanged image. Open a finished run outside Replay to retest. Older reports with recommendations can generate just the proposed room. Use /?report=<run-id> to open a report directly. Live launches start immediately and consume existing credits.

## Setup from the repository root

Use a Conda-enabled PowerShell and Node.js 22 with npm. Check `conda env list` and skip creation if Ripple exists.

```powershell
conda create -n Ripple python=3.11 pip -y
conda activate Ripple
conda install -n Ripple -c conda-forge ffmpeg -y
conda run -n Ripple python -m pip install -r requirements.txt
conda run -n Ripple python --version
conda run -n Ripple python -m pip --version
conda run -n Ripple ffmpeg -version
if (!(Test-Path .env)) { Copy-Item .env.example .env }
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
```

For a new machine, `conda env create -f environment.yml` can replace the manual Conda and pip installation steps. Always reuse Ripple. Never use base, global Python or another virtual environment. Keep secrets in the ignored root .env. The dev server reads only the port settings from that file.

## Start in two terminals

From the repository root, start FastAPI in the first terminal.

```powershell
conda run -n Ripple --no-capture-output python -m backend.app.main
```

In the second terminal, start Vite.

```powershell
Set-Location frontend
npm.cmd run dev
```

Open [the workspace](http://127.0.0.1:5173) or [check backend health](http://127.0.0.1:8000/health). Restart both after port changes.

## Verification

```powershell
conda run -n Ripple python -m scripts.verify_environment
conda run -n Ripple python -m scripts.verify_media
conda run -n Ripple python -m scripts.verify_reactor
conda run -n Ripple python -m scripts.verify_gemini
```

See [project state](docs/PROJECT_STATE.md), [verification](docs/verification.md), [architecture](docs/architecture.md), [provider contracts](docs/api-integration.md) and [handoff prompt](docs/handoff.md).
