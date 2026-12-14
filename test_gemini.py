"""No network or paid requests. Run with conda run -n Ripple python -m unittest test_gemini."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError

from backend.app.gemini import (
    Action, DEFAULT_PROFILE, Gemini, Observation, _media, _validate_observation, settings,
)


def reply(result):
    return SimpleNamespace(output_text=json.dumps(result),
                           usage=SimpleNamespace(total_input_tokens=4, total_output_tokens=5))


def observation(**kwargs):
    data = dict(summary="Turning", person_location="Inside", person_state="Turning",
                environment_state="Sunlit", observed_actions=["Turning"],
                successful_interactions=[], inferred_concerns=[],
                evidence=[{"time": 2.2, "text": "Both crutches visible"}],
                character_consistent=True, mobility_aid_consistent=True, camera_consistent=True,
                room_geometry_consistent=True, reduced_light_established=False, artifacts=[],
                uncertainties=[], valid=True, needs_review=False, objective_completed=False,
                decision="CONTINUE", next_action="Approach sofa", decision_reason="Still turning")
    return Observation.model_validate({**data, **kwargs}).model_dump()


class GeminiTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.usage = []
        self.client = Gemini(self.usage.append)
        self.client._send = AsyncMock()
        self.scene = {"objectives": {"mobility": "Sit", "daily_routine": "Walk from the sofa"}}

    def test_invalid_schema(self):
        for evidence in ([{"time": -1, "text": "Early"}], [{"time": "NaN", "text": "Bad"}]):
            with self.assertRaises(ValidationError):
                observation(evidence=evidence)
        with self.assertRaises(ValidationError):
            Action(action="Walk", prompt="Walk", seconds=21)

    async def test_malformed_json(self):
        self.client._send.return_value = SimpleNamespace(output_text="oops", usage=None)
        with self.assertRaisesRegex(RuntimeError, "invalid_response"):
            await self.client.scene(Path("in.png"), DEFAULT_PROFILE)
        self.assertLessEqual(self.client._send.await_count, 2)

    async def test_quota_exhaustion_is_terminal_and_redacted(self):
        err = Exception("daily quota, confidential message")
        err.status_code = 429
        self.client._send.side_effect = err
        with self.assertRaisesRegex(RuntimeError, "^gemini_quota_exhausted$"):
            await self.client.scene(Path("in.png"), DEFAULT_PROFILE)
        self.assertNotIn("confidential", str(self.usage))
        self.client._send.assert_awaited_once()

    async def test_files_upload_and_processing(self):
        video = Path("large.mp4")
        uploaded = SimpleNamespace(name="file", state=SimpleNamespace(name="PROCESSING"))
        active = SimpleNamespace(uri="mock:video", state=SimpleNamespace(name="ACTIVE"))
        files = SimpleNamespace(upload=AsyncMock(return_value=uploaded), get=AsyncMock(return_value=active))
        with patch.object(Path, "stat", return_value=SimpleNamespace(st_size=80_000_000)), \
                patch("backend.app.gemini.asyncio.sleep", new_callable=AsyncMock):
            part = await _media(SimpleNamespace(files=files), video, 12)
        files.upload.assert_awaited_once_with(file="large.mp4")
        files.get.assert_awaited_once_with(name="file")
        self.assertEqual(part["uri"], "mock:video")
        self.assertEqual(part["processing"]["fps"], 12)
        self.assertNotIn("data", part)

    async def test_rate_limit(self):
        err = Exception("redact me")
        err.status_code = 429
        err.response = SimpleNamespace(headers={"retry-after": "30"})
        self.client._send.side_effect = [err, reply(
            dict(prompt="He turns on two aluminium crutches.", action="Turn", seconds=12))]
        with patch("backend.app.gemini.asyncio.sleep", new_callable=AsyncMock) as delay:
            plan = await self.client.plan(self.scene, DEFAULT_PROFILE, "mobility", [])
            delay.assert_awaited_once_with(30)
        self.assertEqual(plan["seconds"], 12)
        self.assertEqual(self.usage[-1]["total_input_tokens"], 4)
        self.assertNotIn("redact me", str(self.usage))

    async def test_no_reentry_and_no_incident(self):
        for prompt in ("He enters with two crutches.", "He falls with two crutches."):
            self.client._send.return_value = reply(dict(prompt=prompt, action="Turn", seconds=12))
            with self.assertRaisesRegex(RuntimeError, "invalid_plan"):
                await self.client.plan(self.scene, DEFAULT_PROFILE, "mobility",
                                       [{"observation": observation()}])
            self.assertIn("Approach sofa", self.client._send.await_args.args[1][0])

    async def test_checkpoint_and_daily_entry(self):
        self.client._send.return_value = reply(
            dict(prompt="He enters with two crutches.", action="Enter", seconds=10))
        await self.client.plan(self.scene, DEFAULT_PROFILE, "daily_routine",
                               [{"observation": observation(valid=False)}])
        task = self.client._send.await_args.args[1][0]
        self.assertIn("Walk from the entrance", task)
        self.assertIn('"checkpoint": null', task)

    async def test_video_review(self):
        self.client._send.side_effect = [reply(observation(needs_review=True)), reply(observation())]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "prompt.json").write_text("{}")
            (root / "output.mp4").write_bytes(b"testing")
            part = await _media(None, root / "output.mp4", 4)
            self.assertEqual(part["processing"], {"type": "static", "fps": 4})
            result = await self.client.observe(root, 5.0, self.scene, DEFAULT_PROFILE, "mobility", [])
        self.assertEqual(result["model"], settings.gemini_reasoning_model)
        self.assertEqual([entry["fps"] for entry in self.usage],
                         [settings.gemini_video_fps, settings.gemini_review_fps])
        self.assertIn(root / "output.mp4", self.client._send.await_args.args[1])

    def test_continuity_and_visibility(self):
        for agent, obs in [("visibility", observation()), ("mobility", observation(camera_consistent=False))]:
            result = _validate_observation(obs, 5.0, agent)
            self.assertFalse(result["valid"])
            self.assertFalse(result["evidence"])
            self.assertEqual(result["decision"], "RETRY_INVALID_GENERATION")
        self.assertEqual(_validate_observation(observation(), 2.2, "mobility")["decision"], "INCONCLUSIVE")
        self.assertEqual(_validate_observation(observation(artifacts=["blur"]), 5.0,
                                               "mobility")["decision"], "CONTINUE")

    async def test_synthesis_fallback_and_references(self):
        agents = [dict(id="mobility", nodes=[dict(id="one", observation=observation())])]
        ref = dict(agent_id="mobility", node_id="one", time=2.2)
        report = dict(summary="One turn", findings=[dict(kind="success", title="Turn", detail="Both aids",
                      priority="Low", recommendation="Check in person", refs=["E1"])],
                      successes=[], uncertainties=[], limitations=[],
                      conclusions=dict(mobility="Turning", visibility="", accessibility="", daily_routine=""))
        self.client._send.side_effect = [Exception("offline"), reply(report)]
        result = await self.client.synthesize(self.scene, DEFAULT_PROFILE, agents)
        self.assertEqual(result["model"], settings.gemini_model)
        self.assertIn(settings.gemini_model, result["limitations"][0])
        self.assertEqual(result["findings"][0]["refs"], [ref])
        self.assertNotIn("evidence_id", agents[0]["nodes"][0]["observation"]["evidence"][0])
        report["findings"][0]["refs"] = ["E9"]
        self.client._send.side_effect = [reply(report), reply(report)]
        with self.assertRaisesRegex(RuntimeError, "invalid_reference"):
            await self.client.synthesize(self.scene, DEFAULT_PROFILE, agents)
