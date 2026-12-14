"""Read-only local evidence and usage checks. No provider requests."""
import argparse
import json
from collections import Counter, defaultdict
from sqlite3 import connect
from contextlib import closing
from backend.app.core.config import ROOT, settings
from backend.app.store import read


def check(rid):
    db = ROOT / settings.database_url.removeprefix("sqlite:///")
    with closing(connect(db.as_uri()+"?mode=ro", uri=True)) as conn:
        run = json.loads(conn.execute("SELECT state FROM runs WHERE id=?", (rid,)).fetchone()[0])
        assert conn.execute("SELECT count(*) FROM events WHERE run_id=?", (rid,)).fetchone()[0] == run["seq"]
    root = ROOT / settings.output_dir / rid
    report = read(root/"final_report.json")
    assert report == run["report"]
    clips, refs, ids = [], set(), set()
    checkpoints = {}
    for agent in run["agents"]:
        valid = {}
        if agent.get("checkpoint_id"):
            key = agent["checkpoint_id"]
            valid[key] = checkpoints[agent["parent_id"], key]
        for n in agent["nodes"]:
            folder = root/n["path"]
            assert folder.parent == root/agent["id"]
            if n["parent_id"]:
                prev = valid[n["parent_id"]]
                assert (folder/"input.png").read_bytes() == (prev/"last_frame.png").read_bytes()
            if not n.get("duration"):
                continue
            assert n["generation_id"] not in ids
            ids.add(n["generation_id"])
            clips.append(n)
            assert (folder/"output.mp4").stat().st_size
            assert (folder/"last_frame.png").stat().st_size
            obs = n.get("observation")
            if obs and obs["valid"]:
                if obs.get("checkpoint_safe", True):
                    valid[n["id"]] = checkpoints[agent["id"], n["id"]] = folder
                for e in obs["evidence"]:
                    assert 0 <= e["time"] < n["duration"]
                    refs.add((agent["id"], n["id"], e["time"]))
        print(agent["id"], agent["status"], len(valid), "usable of", len(agent["nodes"]))
    for finding in report["findings"]:
        assert finding["refs"]
        for ref in finding["refs"]:
            assert (ref["agent_id"], ref["node_id"], ref["time"]) in refs
    print(len(report["findings"]), "findings verified against", len(refs), "events")
    print(len(clips), "clips", sum(n["seconds"] for n in clips), "requested seconds",
          round(sum(n["duration"] for n in clips),3), "actual seconds", run["attempts"], "attempts")
    usage = defaultdict(Counter)
    for call in run["usage"]:
        usage[call["model"]].update({k:v for k,v in call.items() if k.endswith("_tokens") and isinstance(v, int)})
        usage[call["model"]][call["operation"]] += 1
    for model, counts in usage.items():
        print(model, dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("id", nargs="?", default="demo-dec13")
    check(parser.parse_args().id)
