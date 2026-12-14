# Provider contracts

Checked 2026-12-13. Live verification completed. See PROJECT_STATE.md for empirical results and known defects.

## Reactor

[FastPAN2 overview](https://docs.reactor.inc/preview/fast-pan2-8q4x2m/overview) · [Image tutorial](https://docs.reactor.inc/preview/fast-pan2-8q4x2m/tutorial) · [Generations API](https://docs.reactor.inc/generations/api-reference)

Set REACTOR_BASE_URL to https://api.reactor.inc and keep REACTOR_API_KEY on the backend. Send `Authorization: Bearer <key>` to the API. Never send that header to signed storage URLs.

1. POST /files with JSON fields `name`, `size` (bytes), `mime_type`. PUT the bytes to `presigned_url` within 15 minutes using the matching Content-Type. Save `file_id`. PNG, JPEG and WebP are supported up to 64 MiB subject to the account limit (default 50 MiB). Images are scaled to cover and center-cropped to 1248 × 704.
2. POST /generations with the returned file ID as a string. Example payload follows.

```json
{
  "model": "reactor/fast-pan2",
  "input": {
    "prompt": "Fixed elevated camera. The closed wooden door opens and a 78-year-old Indian grandfather recovering from hip surgery enters cautiously using two aluminium underarm crutches. He turns toward the sofa.",
    "seconds": 5,
    "starting_frame": "<file_id>"
  }
}
```

3. HTTP 202 returns an id and queued status. GET /generations/{id} every 5–10 seconds, respecting longer Retry-After intervals. Expect queued, running, then succeeded or failed. Record error.code and error.message on failure. Do not retry moderated content. Specific content categories were not verified.
4. On success download each files entry by signed url without auth. Refresh expired links by polling again. Save output.mp4 (silent, fixed 24 fps, 1248 × 704, integer duration 5–20 seconds), last_frame.png and result.json. Compare prompt with the rewritten caption in result.json. Validate the frame before reuploading it via /files for continuation. A generation ID cannot replace the file ID.

The default create rate is 10/minute with a burst of three shared with streaming session creation. Account concurrency remains unverified. Stagger four agents, cap concurrency to available slots and respect Retry-After on 429. no_capacity can count toward the rate. quota_exceeded indicates a quota restriction. Count each creation attempt. Zero disables a fixed cap.


[FastPAN2 schema](https://docs.reactor.inc/preview/fast-pan2-8q4x2m/schema) documents one starting frame. No separate character reference or generation-ID continuation is documented. Use the profile in text. Default prompt_mode is rewrite. raw bypasses rewriting. Stay within 1536 prompt tokens and a 16 KiB request. Five seconds can yield 121 frames including the opening frame. Downloads expire at expires_at. Results are retained 48 hours after completion. Handle HTTP 400 invalid_input, 403 permission errors, 402 spend limits, 429 capacity/quota and 410 expired results separately from terminal job errors. Never log signed links or raw errors.

**Account status.** The configured key is present. Public [pricing](https://api.reactor.inc/pricing) returned HTTP 200 without a FastPAN2 entry. [Billing](https://docs.reactor.inc/resources/billing) session rates cannot establish generation cost. No free FastPAN2 credential check was identified. Fourteen jobs succeeded with up to two concurrent requests. Actual dollar cost and maximum account concurrency remain unknown. Do not exchange streaming tokens as an auth probe.

## Gemini Developer API

**Account evidence.** google-genai 3.9.0 with vertexai=False and GEMINI_API_KEY successfully listed both exact IDs. Both returned 1,048,576 input and 65,536 output limits. Discovery shows catalog visibility only. Both models returned structured inference results. Hydrogen accepted 4 FPS video processing and Neon accepted 12 FPS. Sampling fidelity and maximum quotas are unverified. Hydrogen is the synthesis fallback. The [Cloud platform](https://docs.cloud.google.com/gemini/platform/models/capabilities/video-understanding) uses a different surface. No Cloud project or service account is assumed.

**Published capabilities.** The [catalog](https://ai.google.dev/gemini-api/docs/models) and model cards list image/video input and structured outputs with a unified 1,048,576-token context. Respect the smaller discovered output ceiling too. [Standard paid pricing](https://ai.google.dev/gemini-api/docs/pricing) in USD per million tokens, including thinking in output:

| Model | Role | Input | Output |
|---|---|---:|---:|
| [gemini-4-hydrogen](https://ai.google.dev/gemini-api/docs/models/gemini-4-hydrogen) | scene, video, observation, next decision | 1.50 | 7.50 |
| [gemini-4-neon](https://ai.google.dev/gemini-api/docs/models/gemini-4-neon) | ambiguous evidence and final synthesis | 3.00 | 15.00 |

Neon requires paid access. [Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) vary by project and tier. Check [AI Studio](https://aistudio.google.com/rate-limit) for active allowances before scheduling.

[Video](https://ai.google.dev/gemini-api/docs/video-understanding) defaults to static 1 FPS. For client.interactions.create use video processing {"type":"static","fps":4}, increasing to 12 for selected segments. SDK static processing exposes fps and VideoMetadata accepts both within (0,24]. Verify actual sampling with timestamped footage before relying on brief contacts. Send inline base64 media for short clips with total request under 100 MB, allowing encoding overhead. For larger files use client.files.upload and poll client.files.get until ACTIVE with timeout and failure handling. Pass uri and mime_type. [Files](https://ai.google.dev/gemini-api/docs/files) specifies 2 GB per file, 20 GB per project and 48-hour retention. Use those conservative caps despite higher paid figures in the video guide.

Use [structured output](https://ai.google.dev/gemini-api/docs/structured-output) with application/json and Pydantic model_json_schema(). Validate output_text with model_validate_json(), then check timestamps and evidence against the clip. For [localization](https://ai.google.dev/gemini-api/docs/image-understanding) use ymin,xmin,ymax,xmax normalized to 0–1000 and map to the original after checking landmarks.

