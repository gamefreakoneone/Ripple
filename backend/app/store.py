"""Single-process transactional event store. Each event freezes the entire graph."""
import json
import sqlite3
import zlib
from datetime import datetime, timezone
from pathlib import Path
from .core.config import ROOT, settings

BRANCHES = ("mobility", "visibility", "accessibility", "daily_routine")


def now():
    return datetime.now(timezone.utc).isoformat()


def save(file: Path, data):
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf8")
    temp.replace(file)


def read(file):
    return json.loads(file.read_text(encoding="utf-8-sig"))


class Store:
    def __init__(self, root=None):
        self.base = root / "runs" if root else ROOT / settings.output_dir
        self.base.mkdir(exist_ok=True, parents=True)
        self.db = sqlite3.connect(root / "ripple.db" if root else
                                  ROOT / settings.database_url.removeprefix("sqlite:///"))
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS runs (
          id TEXT PRIMARY KEY, token TEXT UNIQUE, state TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events (
          run_id TEXT REFERENCES runs(id), seq INTEGER, type TEXT, snapshot BLOB,
          PRIMARY KEY(run_id,seq));
        CREATE VIEW IF NOT EXISTS agents AS
          SELECT runs.id run_id, a.value->>'id' agent_id, a.value state
          FROM runs, json_each(runs.state,'$.agents') a;
        CREATE VIEW IF NOT EXISTS nodes AS
          SELECT run_id, agent_id, n.value->>'id' node_id, n.value->>'parent_id' parent_id,
          n.value->>'generation_id' generation_id, n.value state
          FROM agents, json_each(agents.state,'$.nodes') n;
        """)
        for (data,) in self.db.execute("SELECT state FROM runs WHERE state->>'status'='running'").fetchall():
            run = json.loads(data)
            run.update(status="interrupted")
            self.emit(run, "run.interrupted")

    def get(self, value, by_token=False):
        row = self.db.execute("SELECT state FROM runs WHERE " +
                              ("token" if by_token else "id") + "=?", (value,)).fetchone()
        return json.loads(row[0]) if row else None

    def history(self):
        keys = ("id", "created_at", "mode", "profile", "status", "saved_demo")
        return [{k: r.get(k) for k in keys} for (s,) in
                self.db.execute("SELECT state FROM runs ORDER BY state->>'saved_demo' DESC,rowid DESC")
                for r in [json.loads(s)]]

    def events(self, rid, after=0):
        for (blob,) in self.db.execute(
                "SELECT snapshot FROM events WHERE run_id=? AND seq>? ORDER BY seq", (rid, after)):
            yield json.loads(zlib.decompress(blob))

    def emit(self, run, kind, token=None, **details):
        run["seq"] += 1
        event = dict(seq=run["seq"], type=kind, at=now(), **details)
        rid = run["id"]
        with self.db:
            self.db.execute("""INSERT INTO runs VALUES(?,?,?)
                            ON CONFLICT(id) DO UPDATE SET state=excluded.state""",
                            (rid, token, json.dumps(run)))
            self.db.execute("INSERT INTO events VALUES(?,?,?,?)", (
                rid, run["seq"], kind, zlib.compress(json.dumps(dict(event, run=run)).encode(), 1)))
        with (self.base / rid / "events.jsonl").open("a", encoding="utf8") as f:
            print(json.dumps(event), file=f)

