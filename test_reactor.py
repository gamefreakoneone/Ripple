"""Offline transport and real FFmpeg tests. No provider connection or credential required."""
import asyncio
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import httpx
from PIL import Image
from pydantic import SecretStr

from backend.app.reactor import BASE, Reactor, settings, validate_media


class ReactorTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        Image.new("RGB", (1248, 704), "black").save(self.folder / "input.png")
        self.enterContext(patch.multiple(settings, reactor_api_key=SecretStr("fixture"),
                                         reactor_base_url=BASE, max_retries=2))
        self.events = []
        self.posts = []
        self.requests = []
        self.handler = None
        self.api = Reactor(httpx.MockTransport(self.transport))

    def transport(self, request):
        self.requests.append(request.url.path)
        if request.url.host == "api.reactor.inc":
            self.assertEqual(request.headers["authorization"], "Bearer fixture")
        else:
            self.assertNotIn("authorization", request.headers)
        if request.url.path == "/generations":
            self.posts.append(json.loads(request.content))
        if self.handler:
            override = self.handler(request)
            if override is not None:
                return override
        if request.url.path == "/files":
            return httpx.Response(201, json={"file_id": "file", "presigned_url": "https://storage.test/upload"})
        if request.url.path == "/upload":
            self.assertEqual(request.content, (self.folder / "input.png").read_bytes())
            self.assertEqual(request.headers["Content-Type"], "image/png")
            return httpx.Response(200)
        if request.url.path == "/generations":
            return httpx.Response(202, json={"id": "job-1"})
        if request.url.path == "/generations/job-1":
            return httpx.Response(200, json={"status": "succeeded", "files": [
                {"name": name, "url": "https://storage.test/" + name + "?sig=private"}
                for name in ("output.mp4", "result.json")]})
        if request.url.path == "/output.mp4":
            return httpx.Response(200, content=b"video")
        if request.url.path == "/result.json":
            return httpx.Response(200, json={"url": "private", "messages": [{"type": "clip_generated",
                "data": {"clip": {"caption": "the door", "rewrite_status": "ok",
                                   "extra": "https://storage.test/private"}}}]})
        self.fail("Unexpected route")

    def notify(self, event, **fields):
        self.events.append((event, fields))

    async def generate(self, **kw):
        return await self.api.generate(self.folder, "Open the door", 5, self.notify, **kw)

    async def test_rate_limit_then_success_and_resume(self):
        limits = iter([True, False])
        sleeps = []

        async def advance(delay):
            sleeps.append(delay)
            self.api.next_post = 0

        def handler(request):
            if request.url.path == "/generations" and next(limits):
                return httpx.Response(429, json={"error": "no_capacity"}, headers={"Retry-After": "14"})
        self.handler = handler
        with patch("backend.app.reactor.asyncio.sleep", advance), \
             patch("backend.app.reactor.validate_media", return_value={"duration": 5}):
            result = await self.generate(raw=True)
            self.assertEqual(result["rewrite_status"], "ok")
            self.assertIn(14, sleeps)
            self.assertEqual(self.posts[-1]["input"]["starting_frame"], "file")
            self.assertEqual(self.posts[-1]["input"]["prompt_mode"], "raw")
            self.assertEqual(self.events[-1], ("generation.submitted", {"generation_id": "job-1"}))
            self.assertNotIn("private", (self.folder / "result.json").read_text())
            self.assertNotIn("private", (self.folder / "request.json").read_text())
            self.assertEqual((self.folder / "generation_id.txt").read_text(), "job-1")
            await self.generate()
            self.assertEqual(len(self.posts), 2)

    async def test_unknown_submission_cannot_be_retried(self):
        def handler(request):
            if request.url.path == "/generations":
                raise httpx.ReadTimeout("secret")
        self.handler = handler
        for _ in range(2):
            with self.assertRaisesRegex(RuntimeError, "^unknown_submission$"):
                await self.generate()
        self.assertEqual(len(self.posts), 1)

    async def test_upload_failure(self):
        self.handler = lambda r: httpx.Response(403) if r.method == "PUT" else None
        with self.assertRaisesRegex(RuntimeError, "artifact_expired"):
            await self.generate()
        self.assertFalse(self.posts)

    async def test_pending_generation_timeout(self):
        self.handler = lambda r: httpx.Response(200, json={"status": "queued"})
        self.api.poll_timeout = .02
        with self.assertRaisesRegex(RuntimeError, "generation_timeout"):
            await self.generate(generation_id="job-1")
        self.assertFalse(self.posts)

    async def test_terminal_errors_and_billing(self):
        for status, body, error in [(402, {}, "credits_exhausted"), (401, {}, "authentication_failed"),
                (403, {}, "permission_denied"), (410, {}, "generation_expired"),
                (200, {"status": "failed", "error": {"code": "moderated"}}, "moderated")]:
            self.handler = lambda r: httpx.Response(status, json=body)
            with self.assertRaisesRegex(RuntimeError, error):
                await self.generate(generation_id="job-1")
        self.assertFalse(self.posts)

    async def test_cancel(self):
        self.handler = lambda r: httpx.Response(200) if r.method == "DELETE" else None
        await self.api.cancel("job-1")
        self.assertEqual(self.requests, ["/sessions/job-1"])

    async def test_stop_during_submission_preserves_receipt(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def delayed(request):
            if request.url.path == "/generations":
                entered.set()
                await release.wait()
            return self.transport(request)

        self.api.transport = httpx.MockTransport(delayed)
        task = asyncio.create_task(self.generate())
        await asyncio.wait_for(entered.wait(), 2)
        task.cancel()
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual((self.folder / "generation_id.txt").read_text(), "job-1")
        self.assertEqual(len(self.posts), 1)

    async def test_expired_video_link_repolls_same_job(self):
        expired = iter([True, False])
        def handler(request):
            if request.url.path == "/output.mp4" and next(expired):
                return httpx.Response(403)
        self.handler = handler
        with patch("backend.app.reactor.validate_media", return_value={"duration": 5}):
            await self.generate(generation_id="job-1")
        self.assertEqual(self.requests.count("/generations/job-1"), 2)
        self.assertFalse(self.posts)

    def test_long_action_durations(self):
        for seconds in (10, 12, 15):
            subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i",
                            "color=c=black:s=1248x704:r=24", "-t", str(seconds), "-c:v", "mpeg4",
                            str(self.folder/"output.mp4")], check=True)
            self.assertAlmostEqual(validate_media(self.folder, seconds)["duration"], seconds)

    def test_missing_mismatched_and_matching_png(self):
        video = self.folder / "output.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=black:s=1248x704:r=24", "-frames:v", "121", "-c:v", "mpeg4",
                        str(video)], check=True)
        meta = validate_media(self.folder, 5)
        self.assertEqual(meta["frame_source"], "ffmpeg")
        self.assertEqual(meta["frames"], 121)
        self.assertAlmostEqual(meta["duration"], 121 / 24, places=3)
        self.assertEqual(validate_media(self.folder, 5)["frame_source"], "provider")
        Image.new("RGB", (1248, 704), "white").save(self.folder / "last_frame.png")
        self.assertEqual(validate_media(self.folder, 5)["frame_source"], "ffmpeg")
        video.write_bytes(b"corrupt")
        with self.assertRaisesRegex(RuntimeError, "invalid_video"):
            validate_media(self.folder, 5)
