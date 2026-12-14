# Independent investigations

Default profile: A 78-year-old Indian grandfather recovering from hip surgery. He relies on two aluminium underarm crutches for mobility, moves cautiously, has difficulty turning in confined spaces, and experiences limited balance when reaching for objects.

Each original branch loads its immutable starting frame, profile and objective. In its first prompt the door opens and the grandfather enters from outside using both crutches. Keep the camera fixed. Describe intent without scripting success or harm. After entry, continue from the visible pose and location. Never restart entry or add a second person. If entry or identity cannot be established, flag invalid instead of inventing continuity.

| Branch | Example investigation |
|---|---|
| Mobility | Enter, approach the sofa, turn around furniture or approach a chair to sit. |
| Visibility | Let daylight fade as he enters, locate the unlit lamp, approach and reach for its chain. Compare door, window and furniture geometry to the sunny original. Lighting changes stay in this branch. |
| Accessibility | Investigate the high medicine shelf, remote or another reach requiring posture changes. |
| Daily routine | Respond to a ringing landline, get water at the side table or return to the sofa. Treat ringing as scenario context because clips are silent. |

```mermaid
stateDiagram-v2
  [*] --> Plan
  Plan --> Upload
  Upload --> Submit
  Submit --> Poll
  Poll --> Download: succeeded
  Poll --> Failed: terminal error
  Download --> Validate
  Validate --> Observe: valid
  Validate --> Invalid: corrupted or inconsistent
  Observe --> Decide: validated observation
  Decide --> Plan: continue with branch frame and budget
  Decide --> Stop: complete or exhausted
  Decide --> Invalid: insufficient evidence
```

Per step, save the action prompt, upload the current input and submit one job. Poll, download MP4, last frame and result metadata. Probe dimensions, timing and decode integrity. Compare the final frame to the clip ending. If missing or unreadable, decode through the last valid frame with FFmpeg and record provenance. Reject geometry drift and impossible transitions as checkpoints. Assess partial clips separately for independent timestamped evidence. An artifact alone cannot support a concern. A valid observation with checkpoint_safe false can contribute evidence but cannot supply a frame. Older observations use valid when checkpoint_safe is absent. Hydrogen returns timestamped interactions, uncertainties, model artifacts and supporting evidence. Validate schema and chronology. Successful uneventful actions count as evidence. Escalate ambiguity to Neon when warranted.

The demo opens a single side investigation at the first safe Daily Routine checkpoint. It explores watching TV from the sofa while the primary goal remains answering the phone. The child has three attempts and no nested forks. Each path gets one retry for generation artifacts. The origin observation explains why the investigation opened. The physical checkpoint may be earlier. A retest uses only selected primary objectives and the proposed empty room. Compare clear struggles with completed goals, requiring shared objects for a persistent issue. Missing evidence is inconclusive.

Persist every transition and emit ordered React Flow events after commitment. State includes starting/current paths, objective, prompt and observation histories, status, remaining budget, evidence references and decision with reason. Only continue when a concrete unresolved objective and a validated frame remain. Keep invalid separate from stop when extending both existing schemas.
