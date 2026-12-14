"""Offline checks for localized defects, independent forks and proposed layouts."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image
from pydantic import ValidationError

from backend.app.engine import Engine, artifact_budget_spent
from backend.app.gemini import Action, Gemini, _context, _validate_observation, DEFAULT_PROFILE
from backend.app.layout import prepare_layout, compare, original_samples
from test_gemini import observation, reply


def crossing():
    return observation(
        reliability="partial", valid=False, checkpoint_safe=False,
        decision="RETRY_INVALID_GENERATION", room_geometry_consistent=False,
        artifact_events=[dict(time=5, description="Body passes through chair")],
        evidence=[dict(time=4, text="He approaches the chair", concern="Route may be narrow",
                       difficulty="observed", spatial_support="The input and room both show the chair on his route")],
        follow_ups=[dict(goal="Check the opposite route", time=4, reason="Chair occupies route")])


class Investigations(IsolatedAsyncioTestCase):
    def test_single_artifact_retry(self):
        broken = dict(valid=True, checkpoint_safe=False)
        self.assertFalse(artifact_budget_spent([], broken))
        prior = [dict(decision="RETRY_INVALID_GENERATION"), dict(decision="CONTINUE")]
        self.assertTrue(artifact_budget_spent(prior, broken))
        self.assertFalse(artifact_budget_spent(prior, dict(valid=True, checkpoint_safe=True)))

    def test_clip_range(self):
        for seconds in (10, 12, 15):
            self.assertEqual(Action(action="Turn", prompt="Turn", seconds=seconds).seconds, seconds)
        for seconds in (5, 9, 16):
            with self.assertRaises(ValidationError):
                Action(action="Turn", prompt="Turn", seconds=seconds)

    def test_partial_evidence_and_checkpoint(self):
        obs = _validate_observation(crossing(), 12, "mobility")
        self.assertTrue(obs["valid"])
        self.assertEqual(obs["evidence"][0]["difficulty"], "possible")
        self.assertEqual(obs["artifact_events"][0]["time"], 5)
        self.assertFalse(obs["checkpoint_safe"])
        self.assertEqual(len(obs["follow_ups"]), 1)
        prior = observation(person_state="At the entrance")
        context = _context({"objectives": {"mobility": "Sit"}}, DEFAULT_PROFILE, "mobility",
                           [{"observation": prior}, {"observation": obs}])
        self.assertEqual(context["checkpoint"], prior)
        self.assertEqual(context["history"][-1]["observation"]["inferred_concerns"], ["Route may be narrow"])

    def test_unsupported_and_corrupt(self):
        obj = crossing()
        obj["evidence"][0]["spatial_support"] = ""
        result = _validate_observation(obj, 10, "mobility")
        self.assertFalse(result["follow_ups"])
        self.assertFalse(result["inferred_concerns"])
        self.assertEqual(result["evidence"][0]["difficulty"], "none")
        for key, value in [("camera_consistent", False), ("reliability", "unreliable")]:
            result = _validate_observation({**crossing(), key: value}, 10, "mobility")
            self.assertFalse(result["valid"])
            self.assertFalse(result["evidence"])
            self.assertFalse(result["checkpoint_safe"])

    async def test_partial_synthesis(self):
        client = Gemini(lambda info: None)
        finding = dict(title="Chair", why="Less room for crutches", detail="Approaching chair",
                       priority="Medium", recommendation="Check the route", kind="possible", refs=["E1"])
        client._send = AsyncMock(return_value=reply(dict(summary="Check the chair", findings=[finding],
            successes=[], uncertainties=[], limitations=[], conclusions={"mobility": "Unconfirmed"})))
        obs = _validate_observation(crossing(), 12, "mobility")
        agents = [dict(id="mobility", nodes=[dict(id="test", observation=obs)])]
        report = await client.synthesize({}, DEFAULT_PROFILE, agents)
        self.assertEqual(report["findings"][0]["refs"][0]["time"], 4)
        self.assertEqual(report["findings"][0]["kind"], "possible")
        obs["evidence"][0].update(difficulty="none", spatial_support="")
        self.assertFalse((await client.synthesize({}, DEFAULT_PROFILE, agents))["findings"])

    async def test_report_repairs_missing_path_and_preserves_exclusions(self):
        client = Gemini(lambda info: None)
        first = dict(title="Chair", detail="Narrow gap", priority="Medium",
                     recommendation="Move chair", kind="possible", refs=["E1"])
        second = dict(first, title="Shelf", recommendation="Lower items", refs=["E2"])
        initial = dict(summary="Review placement", findings=[first], successes=[],
                       uncertainties=[], limitations=[], conclusions={})
        repaired = dict(initial, findings=[first, second], exclusions=[
            dict(refs=["E3"], reason="The later view shows open floor beside the stool.")])
        client._send = AsyncMock(side_effect=[reply(initial), reply(repaired)])
        agents = [dict(id=key, nodes=[dict(id=key+"-1", observation=observation(evidence=[
            dict(time=i+1, text=key, difficulty="possible", concern=key,
                 spatial_support="Confirmed in the original and input")
        ]))]) for i, key in enumerate(("mobility", "accessibility", "daily_routine_side1"))]
        result = await client.synthesize({}, DEFAULT_PROFILE, agents)
        self.assertEqual(result["review_audit"], dict(total=3, included=["E1", "E2"],
                                                      excluded=["E3"], missing=[]))
        self.assertEqual(result["findings"][1]["refs"][0]["agent_id"], "accessibility")
        self.assertEqual(result["exclusions"][0]["refs"][0]["time"], 3)
        self.assertEqual(client._send.await_count, 2)

    async def test_unresolved_coverage_keeps_original_evidence(self):
        client = Gemini(lambda info: None)
        partial = dict(summary="Review placement", findings=[], successes=[],
                       uncertainties=[], limitations=[], conclusions={})
        client._send = AsyncMock(side_effect=[reply(partial), reply(partial)])
        obs = _validate_observation(crossing(), 12, "mobility")
        result = await client.synthesize({}, DEFAULT_PROFILE, [
            dict(id="mobility", nodes=[dict(id="one", observation=obs)])])
        self.assertEqual(result["review_audit"]["missing"], ["E1"])
        self.assertIn("Route may be narrow", result["uncertainties"])
        self.assertEqual(client._send.await_count, 2)

    def test_fork_limit_and_inheritance(self):
        engine = Engine(Mock())
        group = Mock()
        group.create_task.side_effect = lambda coroutine: coroutine.close()
        parent = dict(id="visibility", objective="Approach the lamp")
        run = dict(agents=[parent])
        obs = _validate_observation(crossing(), 12, "mobility")
        node = dict(id="two", observation=obs)
        for goal in ("Approach the lamp", "Turn left", "Turn left.", "Check the table", "Look outside"):
            obs["follow_ups"][0]["goal"] = goal
            engine.fork(run, parent, node, {"id": "one"}, None, None, group)
        first, second = run["agents"][1:]
        engine.fork(run, first, node, None, None, None, group)
        self.assertEqual(group.create_task.call_count, 2)
        self.assertIsNot(first["nodes"], second["nodes"])
        self.assertEqual(first["checkpoint_id"], "one")
        self.assertEqual(first["origin_id"], "two")

    async def test_image_validation(self):
        ai = Mock()
        run = dict(id="test", seq=1, mode="live", scene={}, report={"findings": [
            dict(kind="possible", recommendation="Move chair", refs=["E1"])]})
        with TemporaryDirectory() as folder, patch("backend.app.layout.edit_room",
                new=AsyncMock(return_value=Image.new("RGB", (1248, 704)))):
            Image.new("RGB", (1248, 704)).save(Path(folder)/"environment.png")
            for valid in (True, False):
                ai._ask = AsyncMock(side_effect=[dict(marks=[
                    dict(number=1, box=[123, 245, 800, 900], change="Move chair"),
                    dict(number=1, box=[30, 20, 1500, 400], change="Invalid")]),
                    dict(empty=True, doorway_clear=True, same_geometry=valid, only_requested_changes=True, confirmed_numbers=[1])])
                layout = await prepare_layout(ai, Path(folder), run)
                self.assertEqual("url" in layout, valid)
                self.assertEqual(run["report"]["findings"][0]["box"], [123, 245, 800, 900])

    def test_comparison_requires_evidence(self):
        def run(difficulty):
            obs = observation()
            obs["evidence"][0].update(difficulty=difficulty, objects=["chair"])
            return dict(mode="live", agents=[dict(id="mobility", status="completed", objective="Turn",
                        nodes=[dict(id="one", observation=obs)])])
        for before, after, expected in [("observed", "none", "Appears improved"),
                                       ("observed", "possible", "Inconclusive"),
                                       ("none", "observed", "New concern"),
                                       ("observed", "observed", "Issue remains")]:
            self.assertEqual(compare(original_samples(run(before)), run(after))[0]["verdict"], expected)
        missing = run("none")
        missing["agents"][0]["nodes"].clear()
        self.assertEqual(compare(original_samples(run("observed")), missing)[0]["verdict"], "Inconclusive")
