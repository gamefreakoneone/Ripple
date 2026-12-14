# Ripple | 13 December 2026

## Review coverage

Gemini evaluates each valid observed difficulty and each possible concern with independent spatial evidence. The report groups repeated sightings, separates different fixes and records the evidence IDs reviewed, excluded with reasons or still missing in review_audit. An incomplete Neon review triggers at most one Hydrogen coverage repair. POST /api/runs/{rid}/layout?review_seq=<current sequence> reuses saved observations to refresh a live report and image without new video submissions. This uses Gemini credits. An incomplete refresh preserves the previous report.

## Refinement after the saved demo

New runs support 10–15 second actions, partial evidence with independent checkpoint checks, timestamped difficulty indicators, automatic side investigations, plain-language findings, original-photo markers and Gemini-verified Nano Banana proposals. POST /api/runs/{rid}/retest accepts goals and idempotency_key and creates a separate run with the selected original objectives. Retests use the original mode and skip forks and further redesigns.

The current demo uses a single Daily Routine fork for watching TV from the sofa, a primary phone objective, and one artifact retry per path. The backend exposes demo_version 3 on /api/providers. Live launches check this before submitting. POST /api/runs/{rid}/layout creates a layout from a finished report without running any videos. The room editor has been exercised on a saved live run. The new simulation flow was exercised with mock media. Free model discovery listed the configured image model. Live video generation with the new prompts and a live retest remain unverified. The protected demo below predates these changes. Follow AGENTS.md for use of existing credits.

## Original build

The local app now implements the four-branch investigation, media pipeline, review, synthesis, history and replay. The hackathon request explicitly authorized development and live verification across phases 2–7 with existing credits. The former single-step gate and 12-job ceiling are retired. No billing changes or paid top-ups.

- backend/app/main.py serves the local API and ordered WebSockets. engine.py runs native asyncio branches. store.py writes SQLite state and compressed snapshots plus a local JSONL event index.
- reactor.py handles HTTPS upload, paced generation, receipts, recovery, download and FFprobe/FFmpeg validation. gemini.py handles structured planning, clip review, decisions and synthesis. fixtures.py is offline only.
- frontend/src contains the React Flow workspace, Zustand session, video inspection, timestamp links, report and replay.
- Live run demo-dec13 in outputs/runs uses the untouched supplied original scene crop. The initial accepted entrance and its Gemini review were imported, then the remaining branches ran concurrently. Initial event times reflect import. Run resumed from checkpoints after correcting planning guards. Provider calls used a bounded demo preset of four attempts per branch, 16 total, concurrency two and one retry. No global cap by default for new runs.
- 14 real clips, nine usable within stated limitations. Accessibility reaches the shelf. Other goals remain inconclusive. A raw dusk retry smeared the room. The next attempt preserved the layout using reduced input exposure in Visibility only. Rewriting is the default. Missing aids, objects changing after occlusion and motion stalls remain common. Neon 12 FPS review showed grip and object identity cannot be established. Do not claim a verified medicine retrieval.
- Run locally using README. Keep outputs/ripple.db and outputs/runs together. Do not commit household media or credentials. Use History for replay. Reports are exploratory hypotheses.

## Verification and archive

The protected demo has 187 ordered events. Open http://127.0.0.1:5173/?replay=demo-dec13 or History → Saved demo → Replay. Status is partial because three branches were inconclusive. The reviewed report supersedes the earlier snapshots. Six findings reference events drawn from 35 usable timestamps. There were 14 submissions and 99.583 decoded seconds. Hydrogen handled 35 requests (210,266 tokens). Neon handled four (63,079 tokens), including a dedicated 12 FPS review. Actual charges were not returned.

All four free checks and 22 unittests passed. scripts/verify_run.py confirmed archived media, checkpoint bytes, citations and usage. TypeScript and Vite built with one nonfatal React Flow directive warning. Edge desktop and mobile viewport checks exposed and corrected card hit testing and resize behavior. Verified mock launch, refresh, saved live video seek, history and all replay events. The real investigation was driven by the Python engine. Browser launch was tested with mock to avoid duplicate spending.

Next useful test is a separately authorized fresh live run with shorter actions and close monitoring of drift. Do not reuse the demo ID. Never infer that the lamp was operated, the landline answered, or the container retrieved.

Post-restart Edge verification passed at 1440×900. Direct replay reached 187/187. Inline playback, Accessibility step 3 seek, JSON download and four-page PDF printing worked. No console errors or browser requests beyond local reads. The final frontend build includes an explicit inline play control and adjusted camera framing.
