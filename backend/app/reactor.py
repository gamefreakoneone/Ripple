"""FastPAN2 transport. Each directory is one durable submission, including on restart."""
import asyncio
from contextlib import asynccontextmanager
from fractions import Fraction
import json
import logging
import math
from pathlib import Path
import random
import re
import subprocess
from time import monotonic

import httpx
from PIL import Image, ImageChops, ImageStat

from .core.config import settings

# HTTPX's normal INFO line includes the full URL, including temporary signatures.
for logger in ("httpx", "httpcore"):
    logging.getLogger(logger).setLevel(logging.WARNING)

BASE = "https://api.reactor.inc"
SIZE = (1248, 704)
TERMINAL = {"step_failed", "start_refused", "model_error", "interrupted", "timed_out",
            "canceled", "moderated", "credits_exhausted", "api_key_spend_limit_reached", "no_result"}


def _write(path, data):
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def _safe(value):
    """Keep captions and metrics but discard links, key fields and signed material."""
    if isinstance(value, dict):
        return {k: _safe(v) for k, v in value.items()
                if not re.search(r"url|uri|token|auth|key|secret|sign|header|cookie|credential", k, re.I)}
    if isinstance(value, list):
        return [_safe(v) for v in value]
    if isinstance(value, str):
        return re.sub(r"(?i)https?://\S+|rk_\S+|AIza\S+|Bearer\s+\S+", "[redacted]", value)
    return value


def _retry_after(response):
    try:
        delay = float(response.headers.get("retry-after", "0"))
        return delay if math.isfinite(delay) and delay > 0 else 0
    except ValueError:
        return 0


def _error(response, storage):
    status = response.status_code
    try:
        data = response.json()
        code = data.get("error")
        if isinstance(code, dict):
            code = code.get("code")
        quota = str(data.get("quota_type", "")).lower()
    except (ValueError, AttributeError):
        code, quota = None, ""
    if storage and status in (401, 403, 404, 410):
        return "artifact_expired"
    if code == "api_key_spend_limit_reached":
        return code
    if status == 429:
        if code == "no_capacity":
            return "no_capacity"
        if "concurrent" in quota or "concurrency" in quota or "session" in quota and "rate" not in quota:
            return "concurrency_limit"
        if code == "quota_exceeded" and "rate" not in quota and not _retry_after(response):
            return "quota_exceeded"
        return "rate_limited"
    return {400: "invalid_input", 401: "authentication_failed", 402: "credits_exhausted",
            403: "permission_denied", 404: "not_found", 410: "generation_expired",
            413: "request_too_large", 503: "unavailable"}.get(status, "provider_error")


def validate_media(folder: Path, seconds: int) -> dict:
    """Decode all frames, verify timing and compare the supplied PNG with the decoded end."""
    video, frame = folder / "output.mp4", folder / "last_frame.png"
    decoded = folder / "decoded.png"
    try:
        meta = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json",
                               str(video)], capture_output=True, check=True, timeout=30)
        stream, = json.loads(meta.stdout)["streams"]
        duration = float(stream["duration"])
        if (stream["codec_type"] != "video" or (stream["width"], stream["height"]) != SIZE
                or Fraction(stream["avg_frame_rate"]) != 24 or not math.isfinite(duration)
                or (seconds >= 10 and duration < 10) or abs(duration - seconds) > .15):
            raise ValueError
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y", "-i", str(video),
                        "-vf", f"select=gte(n\\,{int(stream['nb_frames']) - 1})",
                        "-fps_mode", "vfr", "-frames:v", "1", "-threads", "1", str(decoded)],
                       check=True, capture_output=True, timeout=90)
        with Image.open(decoded) as last:
            last.load()
            source = "ffmpeg"
            try:
                with Image.open(frame) as png:
                    if png.format == "PNG" and png.size == SIZE:
                        diff = ImageChops.difference(png.convert("RGB"), last.convert("RGB"))
                        if max(ImageStat.Stat(diff).mean) < 6:
                            source = "provider"
            except (OSError, ValueError, Image.DecompressionBombError):
                pass
        if source == "ffmpeg":
            decoded.replace(frame)
        return {"duration": duration, "frame_source": source, "frames": int(stream["nb_frames"]),
                "width": SIZE[0], "height": SIZE[1], "fps": 24}
    except (KeyError, ValueError, TypeError, OSError, ZeroDivisionError, subprocess.SubprocessError):
        raise RuntimeError("invalid_video") from None
    finally:
        decoded.unlink(missing_ok=True)


class Reactor:
    def __init__(self, transport=None):
        self.transport = transport
        self.gate = asyncio.Condition()
        self.pace = asyncio.Lock()
        self.active = 0
        self.primary_waiters = 0
        self.waiting = 0
        self.limit = min(2, settings.max_concurrent_simulations)
        self.next_post = 0
        self.poll_timeout = 1200

    @asynccontextmanager
    async def _slot(self, side=False):
        async with self.gate:
            if not side:
                self.primary_waiters += 1
            try:
                await self.gate.wait_for(lambda: self.active < self.limit and (not side or not self.primary_waiters))
            finally:
                if not side:
                    self.primary_waiters -= 1
                    self.gate.notify_all()
            self.active += 1
        try:
            yield
        finally:
            async with self.gate:
                self.active -= 1
                self.gate.notify_all()

    async def _request(self, client, notify, method, path, *, storage=False, **kwargs):
        create = not storage and path == "/generations"
        if storage:
            if httpx.URL(path).scheme != "https":
                raise RuntimeError("unsafe_storage_url")
            url = path
        else:
            if not settings.reactor_api_key or settings.reactor_base_url.rstrip("/") != BASE:
                raise RuntimeError("reactor_not_configured")
            kwargs["headers"] = {"Authorization": "Bearer " + settings.reactor_api_key.get_secret_value()}
            url = BASE + path
        for attempt in range(settings.max_retries + 1):
            if create:
                async with self.pace:
                    while self.next_post > monotonic():
                        await asyncio.sleep(self.next_post - monotonic())
                    self.next_post = monotonic() + 6
                    notify("generation.submitting", attempt=attempt + 1)
            delay = 0
            try:
                if create:
                    # Once sent, collect the receipt even when Stop arrives mid-request.
                    # Deliver cancellation at the next suspension after saving the ID.
                    post = asyncio.create_task(client.request(method, url, **kwargs))
                    try:
                        response = await asyncio.shield(post)
                    except asyncio.CancelledError:
                        try:
                            response = await post
                        finally:
                            asyncio.current_task().cancel()
                else:
                    response = await client.request(method, url, **kwargs)
                if response.is_success:
                    return response
                code = _error(response, storage)
                if create and (response.status_code == 408 or
                               response.status_code >= 500 and response.status_code != 503):
                    raise RuntimeError("unknown_submission")
                if code not in {"rate_limited", "no_capacity", "concurrency_limit", "unavailable"}:
                    raise RuntimeError(code)
                delay = _retry_after(response)
            except httpx.RequestError as exc:
                if create:
                    raise RuntimeError("unknown_submission") from None
                code = "network_timeout" if isinstance(exc, httpx.TimeoutException) else "network_error"
            delay = max(delay, 2**attempt + random.random())
            if create:
                if code in {"concurrency_limit", "no_capacity"}:
                    self.limit = max(1, self.limit - 1)
                    delay = max(10, delay)
                self.next_post = max(self.next_post, monotonic() + delay)
            if attempt == settings.max_retries:
                raise RuntimeError(code)
            notify("generation.retry", reason=code, delay=delay, retry=attempt + 1)
            if create and code == "concurrency_limit":
                async with self.gate:
                    self.waiting += 1
                    try:
                        self.gate.notify_all()
                        await self.gate.wait_for(lambda: self.active - self.waiting < self.limit)
                    finally:
                        self.waiting -= 1
            await asyncio.sleep(delay)

    async def _submit(self, client, folder, prompt, seconds, notify, raw):
        image = (folder / "input.png").read_bytes()
        if not prompt.strip() or not isinstance(seconds, int) or not 5 <= seconds <= 20 or not image:
            raise RuntimeError("invalid_input")
        file = (await self._request(client, notify, "POST", "/files", json={
            "name": "input.png", "size": len(image), "mime_type": "image/png"})).json()
        await self._request(client, notify, "PUT", file["presigned_url"], storage=True, content=image,
                            headers={"Content-Type": "image/png"}, timeout=120)
        body = {"model": settings.reactor_model, "input": {"prompt": prompt, "seconds": seconds,
                "starting_frame": file["file_id"], "prompt_mode": "raw" if raw else "rewrite"}}
        data = json.dumps(body, ensure_ascii=False).encode()
        if len(data) > 16384:
            raise RuntimeError("request_too_large")
        _write(folder / "request.json", data)
        marker = folder / "submission.pending"

        def submitted_event(event, **kw):
            if event == "generation.submitting":
                if (folder / "generation_id.txt").exists():
                    raise RuntimeError("unknown_submission")
                try:
                    marker.touch(exist_ok=False)
                except FileExistsError:
                    raise RuntimeError("unknown_submission") from None
            elif event == "generation.retry":
                marker.unlink(missing_ok=True)
            notify(event, **kw)

        try:
            response = await self._request(client, submitted_event, "POST", "/generations", json=body)
        except RuntimeError as exc:
            if str(exc) != "unknown_submission":
                marker.unlink(missing_ok=True)
            raise
        try:
            job = response.json()["id"]
            if not re.fullmatch(r"[\w-]{1,128}", job):
                raise ValueError
        except (TypeError, KeyError, ValueError):
            raise RuntimeError("unknown_submission") from None
        _write(folder / "generation_id.txt", job.encode())
        notify("generation.submitted", generation_id=job)
        marker.unlink()
        return job, max(5, _retry_after(response))

    async def _poll(self, client, job, notify, delay):
        if not re.fullmatch(r"[\w-]{1,128}", job):
            raise RuntimeError("invalid_generation_id")
        previous = None
        async with asyncio.timeout(self.poll_timeout):
            while True:
                if delay:
                    await asyncio.sleep(delay)
                response = await self._request(client, notify, "GET", "/generations/" + job)
                data = response.json()
                status = data["status"]
                if status == "succeeded":
                    return data
                if status == "failed":
                    code = (data.get("error") or {}).get("code")
                    raise RuntimeError(code if code in TERMINAL else "generation_failed")
                if status not in ("running", "queued"):
                    raise RuntimeError("invalid_provider_response")
                if previous != status:
                    notify("generation.running", provider_status=status)
                    previous = status
                delay = max(5, _retry_after(response))

    async def _download(self, client, folder, data, notify, refreshed):
        urls = {f["name"]: f["url"] for f in data["files"]}
        for name in ("output.mp4", "result.json", "last_frame.png"):
            if name == "last_frame.png" and name not in urls:
                continue
            if name not in urls:
                raise RuntimeError("missing_artifact")
            try:
                response = await self._request(client, notify, "GET", urls[name], storage=True, timeout=120)
            except RuntimeError as exc:
                if name == "last_frame.png" and (refreshed or str(exc) != "artifact_expired"):
                    # The complete MP4 is enough to reconstruct a missing frame locally.
                    continue
                raise
            content = response.content
            if name == "result.json":
                result = _safe(response.json())
                content = json.dumps(result, ensure_ascii=False, indent=2).encode()
            _write(folder / name, content)
        return result

    async def generate(self, folder: Path, prompt: str, seconds: int, notify,
                       generation_id: str | None = None, raw: bool = False) -> dict:
        receipt = folder / "generation_id.txt"
        if receipt.exists():
            saved = receipt.read_text().strip()
            if generation_id and generation_id != saved:
                raise RuntimeError("generation_id_mismatch")
            if not generation_id:
                generation_id = saved
                notify("generation.submitted", generation_id=saved)
        if not generation_id and (folder / "submission.pending").exists():
            raise RuntimeError("unknown_submission")
        try:
            async with self._slot("_side" in folder.parent.name), httpx.AsyncClient(transport=self.transport, timeout=60) as client:
                delay = 0
                if not generation_id:
                    generation_id, delay = await self._submit(client, folder, prompt, seconds, notify, raw)
                for attempt in range(2):
                    data = await self._poll(client, generation_id, notify, delay)
                    try:
                        result = await self._download(client, folder, data, notify, refreshed=bool(attempt))
                        break
                    except RuntimeError as exc:
                        if str(exc) != "artifact_expired" or attempt:
                            raise
                        delay = 0
                self.limit = min(settings.max_concurrent_simulations, self.limit + 1)
            meta = await asyncio.to_thread(validate_media, folder, seconds)
            clip = next((m["data"]["clip"] for m in result.get("messages", [])
                         if m.get("type") == "clip_generated"), {})
            return {**meta, "generation_id": generation_id, "rewrite_status": clip.get("rewrite_status"),
                    "usage": {"seconds": seconds, "model": settings.reactor_model,
                              "provider": _safe(data.get("usage", result.get("usage", {})))}}
        except TimeoutError:
            raise RuntimeError("generation_timeout") from None
        except (TypeError, AttributeError, ValueError, KeyError, httpx.InvalidURL):
            raise RuntimeError("invalid_provider_response") from None

    async def cancel(self, generation_id: str):
        if not re.fullmatch(r"[\w-]{1,128}", generation_id):
            raise RuntimeError("invalid_generation_id")
        async with httpx.AsyncClient(transport=self.transport, timeout=10) as client:
            await self._request(client, lambda *a, **kw: None, "DELETE", "/sessions/" + generation_id)
