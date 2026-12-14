import base64
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.core.config import ROOT, settings
from backend.app.store import Store


class Workflow(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        app.state.root = self.root = Path(self.temp.name)
        self.client = TestClient(app).__enter__()
        self.body = dict(mode="mock", profile="Demo person", idempotency_key="mock-one")
        self.api = "/api/runs"

    def tearDown(self):
        self.client.__exit__(None, None, None)
        app.state.root = None
        self.temp.cleanup()

    def create(self):
        result = self.client.post(self.api, json=self.body)
        self.assertEqual(result.status_code, 200)
        self.uri = self.api + "/" + result.json()["id"]
        return result.json()

    def finish(self):
        for _ in range(200):
            run = self.client.get(self.uri).json()
            if run["status"] != "running":
                return run
            time.sleep(.15)
        self.fail("Timed out")

    def test_reconnect_recursive_report_replay(self):
        with patch("backend.app.engine.Gemini") as gemini, patch("backend.app.engine.Reactor.generate") as gen:
            first = self.create()
            self.assertEqual(self.create()["id"], first["id"])
            with self.client.websocket_connect(self.uri + "/ws?after=1") as ws:
                self.assertEqual(ws.receive_json()["seq"], 2)
            with self.client.websocket_connect(self.uri + "/ws?after=2") as ws:
                self.assertEqual(ws.receive_json()["seq"], 3)
            run = self.finish()
            self.assertEqual(run["status"], "completed", [(a["id"],a.get("error"),len(a["nodes"])) for a in run["agents"]])
            self.assertEqual(len(run["agents"]), 5)
            root = self.root / "runs" / run["id"]
            for a in run["agents"]:
                if a.get("parent_id"):
                    child, = a["nodes"]
                    self.assertEqual(a["parent_id"], "daily_routine")
                    self.assertIn("watch TV", a["objective"])
                    self.assertIn("telephone", run["agents"][3]["objective"])
                    parent = run["agents"][3]["nodes"][0]
                    self.assertEqual(child["parent_id"], parent["id"])
                    self.assertEqual((root/parent["path"]/"last_frame.png").read_bytes(),
                                     (root/child["path"]/"input.png").read_bytes())
                    continue
                n, m = a["nodes"]
                self.assertEqual(m["parent_id"], n["id"])
                self.assertTrue(n["path"].startswith(a["id"]+"/"))
                self.assertEqual((root/n["path"]/"last_frame.png").read_bytes(),
                                 (root/m["path"]/"input.png").read_bytes())
                self.assertEqual(self.client.get(n["video_url"], headers={"Range":"bytes=0-15"}).status_code, 206)
            self.assertEqual(self.client.get(self.uri+"/media/profile.json").status_code, 404)
            self.assertEqual(len(self.client.get(self.uri+"/report").json()["findings"]), 5)
            events = self.client.get(self.uri+"/replay").json()
            self.assertEqual([e["seq"] for e in events], list(range(1, run["seq"]+1)))
            self.assertEqual(events[-1]["run"], run)
            other = Store(self.root)
            self.assertEqual(other.get(run["id"]), run)
            self.assertEqual(other.db.execute("select count(*) from nodes").fetchone()[0], 9)
            other.db.close()
            self.assertEqual(self.client.get(run["layout"]["url"]).status_code, 200)
            data = dict(goals=["visibility"], idempotency_key="repeat")
            retest = self.client.post(self.uri+"/retest", json=data).json()
            self.assertEqual(retest["id"], self.client.post(self.uri+"/retest", json=data).json()["id"])
            self.uri = self.api + "/" + retest["id"]
            result = self.finish()
            self.assertEqual([a["id"] for a in result["agents"]], ["visibility"])
            self.assertEqual(result["report"]["comparison"][0]["verdict"], "Inconclusive")
            gemini.assert_not_called()
            gen.assert_not_called()

    def test_cancel_resume_budget(self):
        self.create()
        cancelled = self.client.post(self.uri+"/cancel", json={}).json()
        self.assertEqual(cancelled["status"], "cancelled")
        with patch.object(settings, "max_total_simulations", 1):
            self.client.post(self.uri+"/resume", json={})
            run = self.finish()
        self.assertEqual(run["attempts"], 1)
        self.assertEqual(run["status"], "partial")

    def test_upload_and_bad_requests(self):
        self.assertEqual(self.client.post(self.api, json={**self.body, "image":"junk"}).status_code, 422)
        self.assertEqual(self.client.post(self.api, json=self.body, headers={"origin":"https://example.org"}).status_code,403)
        data = base64.b64encode((ROOT/"assets/scenes/living-room-pan2.png").read_bytes()).decode()
        result = self.client.post("/api/environments", json={"image":"data:image/png;base64,"+data})
        self.body.update(result.json())
        self.create()
        self.assertEqual(self.client.get(self.uri+"/media/environment.png").status_code,200)
        self.client.post(self.uri+"/cancel", json={})


