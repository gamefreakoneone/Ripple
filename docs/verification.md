# Verification from repository root

These commands never upload media or request inference. The last two provider checks require network access. The Gemini check sends the configured key only to Google's Developer API.

```powershell
conda run -n Ripple python -m scripts.verify_environment
conda run -n Ripple python -m scripts.verify_media
conda run -n Ripple python -m scripts.verify_reactor
conda run -n Ripple python -m scripts.verify_gemini
conda run -n Ripple python -m unittest discover -v
conda run -n Ripple python -m scripts.verify_run demo-dec13
Invoke-RestMethod http://127.0.0.1:8000/health
Push-Location frontend
npm.cmd run build
Pop-Location
git check-ignore .env outputs/ripple.db outputs/runs/example/input.png
git status --short
```

Environment checks the active interpreter, direct pins, pip dependencies, binaries and setting names. Media checks both PNGs with Pillow and FFprobe. Reactor checks configuration and public pricing only. Gemini lists models and constructs local sampling metadata. See [results and limitations](api-integration.md).

On 2026-12-13 all four ran successfully. The original Edge checks at 1440×900 and 390×844 matched the served PNG bytes and profile. Vite emits a nonfatal ignored React Flow use-client warning.

The 33 offline tests cover review coverage, exclusions, bounded review repair, duration, partial evidence, fork limits, layout validation, linked retests, transport failures, media recovery, structured observations, retries, cancellation, independent recursion, persistence, WebSockets and replay. verify_run requires the local archive. It compares checkpoint bytes, event counts, evidence references, timestamps, disk and database reports, and totals provider usage. It does not re-analyze the videos.

For browser QA, select Mock, replace the image, edit the profile, run, refresh, inspect timestamps and use the report to navigate to video. Check History and accelerated Replay. For real footage select Saved demo. No new inference is needed.

For the revised flow, check the amber mock card, the Daily Routine TV side path, its red mock card and the report marker. Start a one-goal mock retest and verify that both comparison videos seek to 2.5 seconds. The preview duplicates the input in mock mode. Provider discovery checks model availability only. The December saved demo uses the previous report format.

The legacy scripts/live_probe.py is isolated. Its Reactor command stops at acceptance and does not collect media. Use the integrated Live flow for explicitly authorized work. Never repeat an uncertain submission. The December hackathon build was authorized for live testing on existing credits only.
