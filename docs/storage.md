# Local persistence

Python sqlite3 uses outputs/ripple.db with foreign keys enabled. Runs hold JSON state including usage, observations, artifact paths, retry history and findings. Agents and nodes are SQL views. Events hold compressed snapshots ordered per run. Each retry of an invalid clip gets a new step pointing to the last usable parent. Media stay on disk. The table below describes logical records. File hashes and separate artifact tables are not required for playback.

```text
outputs/
  ripple.db
  runs/<run_id>/
    environment.png
    proposed.png (optional, served only after verification in live runs)
    profile.json
    configuration.json
    scene_analysis.json
    mobility/step_001/
      input.png
      prompt.json
      request.json
      output.mp4
      last_frame.png
      result.json
      observation.json
      decision.json
    visibility/
    accessibility/
    daily_routine/
    final_report.json
```

Repeat the step layout for every branch. Store sanitized configuration and request metadata. Write downloads to temporary files, verify and rename atomically. Preserve failed attempts under the step with distinct attempt numbers.

| SQLite records | Required information |
|---|---|
| runs, agents | Run ID, profile and image paths, state, objective, budgets, timestamps |
| nodes | Composite run, branch and node key, parent checkpoint ID including a recorded fork when applicable, depth, action and decision |
| attempts | Provider ID, retry index, reserved budget, timestamps, API usage, redacted error |
| artifacts, observations | Relative path, hash, media metadata, source node, structured observations, temporal evidence |
| events, findings | Monotonic run sequence, status, final findings and evidence links |

Resolve paths within the run root and reject traversal and unrelated branch references. Persist state and events in a single transaction. Reopen runs from SQLite and serve local evidence in recorded order without provider calls. Show missing artifacts explicitly. Never regenerate on replay. Keep household media private. Inline small Gemini videos or use temporary Files uploads as described in [provider contracts](api-integration.md).
