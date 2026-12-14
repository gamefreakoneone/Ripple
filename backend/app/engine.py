import asyncio
import json
import re
import shutil
import subprocess
from uuid import uuid4
from .core.config import settings
from .gemini import Gemini, safe_frame, INCIDENT
from .layout import prepare_layout, compare, original_samples
from .reactor import Reactor
from .store import BRANCHES, now, save, read

PHONE = "Reach the telephone and try to answer it."
TV = "Approach the sofa, try to sit down and watch TV."


def artifact_budget_spent(prior, obs):
    return (not safe_frame(obs) and
            any(n.get("decision") == "RETRY_INVALID_GENERATION" for n in prior))


TERMINAL = {"completed", "inconclusive"}
BLOCK = {"credits_exhausted", "api_key_spend_limit_reached", "gemini_spend_limit",
         "gemini_authentication", "gemini_permission",
         "gemini_quota_exhausted", "authentication_failed", "permission_denied"}


def safe_error(exc):
    if isinstance(exc, RuntimeError) and re.fullmatch("[a-z_]{3,60}", str(exc)):
        return str(exc)
    return "internal_" + type(exc).__name__


def config():
    return settings.model_dump(exclude={"reactor_api_key", "gemini_api_key"})


class Engine:
    def __init__(self, store):
        self.store = store
        self.reactor = Reactor()
        self.tasks = {}

    def start(self, profile, mode, image, token, rid=None, baseline=None, goals=None):
        rid = rid or uuid4().hex
        folder = self.store.base / rid
        folder.mkdir(exist_ok=True)
        (folder / "environment.png").write_bytes(image)
        save(folder / "profile.json", dict(profile=profile))
        save(folder / "configuration.json", config())
        run = dict(id=rid, created_at=now(), mode=mode, profile=profile,
                   environment_url=f"/api/runs/{rid}/media/environment.png",
                   status="running", agents=[], report=None, seq=0, usage=[], attempts=0,
                   depth_limit=settings.max_agent_depth, demo_path=True)
        if baseline:
            run.update(baseline_id=baseline["id"], goals=goals, original_samples=original_samples(baseline))
        self.store.emit(run, "run.created", token)
        self.launch(run)
        return run

    def launch(self, run):
        rid = run["id"]
        self.tasks[rid] = asyncio.create_task(self.execute(run))
        self.tasks[rid].add_done_callback(
            lambda task: self.tasks.pop(rid, None) if self.tasks.get(rid) is task else None)

    def launch_layout(self, run, refine=False, review=False):
        rid = run["id"]
        status = run["status"]
        base = self.store.base / rid
        save(base / f"report_{run['seq']}.json", run["report"])
        previous = run["report"]
        if not review:
            run.pop("layout", None)
            run["report"].pop("layout", None)
        run["status"] = "running"
        self.store.emit(run, "synthesis.started" if review else "layout.started")

        async def render():
            def usage(info):
                run["usage"].append(info)
                self.store.emit(run, "provider.usage")
            try:
                ai = Gemini(usage, single_attempt=True) if run["mode"] == "live" else None
                if review:
                    report = await ai.synthesize(run["scene"], run["profile"], run["agents"])
                    if report["review_audit"]["missing"] or not report["findings"]:
                        raise RuntimeError("incomplete_review")
                    if any(n.get("lighting") for a in run["agents"] for n in a["nodes"]):
                        report["limitations"].append("The visibility retry used simulated lower exposure.")
                    run.update(report=report, layout={})
                    self.store.emit(run, "layout.started")
                run["layout"] = await prepare_layout(ai, base, run, refine=refine)
            except asyncio.CancelledError:
                run["layout"] = dict(error="layout_cancelled")
                raise
            except Exception as exc:
                run["layout"] = dict(error=safe_error(exc))
            finally:
                run["status"] = status
                if review and run["report"] is previous:
                    run["review_error"] = run["layout"]["error"]
                    run["layout"] = previous.get("layout", {})
                else:
                    run.pop("review_error", None)
                    run["report"]["layout"] = run["layout"]
                save(base / "final_report.json", run["report"])
                self.store.emit(run, "layout.completed")

        self.tasks[rid] = asyncio.create_task(render())
        self.tasks[rid].add_done_callback(lambda task: self.tasks.pop(rid, None))

    def resume(self, run, depth_limit=None):
        base = self.store.base / run["id"]
        if run.get("report"):
            save(base / f"report_{run['seq']}.json", run["report"])
        save(base / f"configuration_{run['seq']}.json", config())
        run.pop("layout", None)
        run.update(status="running", error=None, report=None)
        longest = max((len(a["nodes"]) for a in run["agents"]), default=0)
        run["depth_limit"] = depth_limit or max(run["depth_limit"], longest + settings.max_agent_depth)
        for agent in run["agents"]:
            if agent["status"] != "completed":
                agent.update(status="pending", error=None)
        self.store.emit(run, "run.resumed")
        self.launch(run)

    async def execute(self, run):
        rid = run["id"]
        base = self.store.base / rid
        emit = self.store.emit
        try:
            if run["mode"] == "mock":
                from .fixtures import Fixtures
                ai = reactor = Fixtures()
            else:
                def usage(info):
                    run["usage"].append(info)
                    emit(run, "provider.usage", usage=info)
                ai, reactor = Gemini(usage), self.reactor
            profile = run["profile"]
            if not run["agents"]:
                emit(run, "scene.analysis.started")
                path = base / "scene_analysis.json"
                if (base / "initial.jsonl").exists() and not run["usage"]:
                    run["usage"].extend(map(json.loads, (base / "initial.jsonl").read_text().splitlines()))
                scene = read(path) if path.exists() else await ai.scene(base / "environment.png", profile)
                if run.get("goals"):
                    scene["objectives"].update(run["goals"])
                elif run.get("demo_path"):
                    scene["objectives"]["daily_routine"] = PHONE
                save(path, scene)
                run["scene"] = scene
                run["agents"] = [dict(id=k, objective=scene["objectives"][k], nodes=[], status="pending")
                                 for k in run.get("goals", BRANCHES)]
                emit(run, "scene.analysis.completed")
            # Launch roots first. Newly discovered children join the same cancellation scope.
            async with asyncio.TaskGroup() as group:
                for agent in run["agents"]:
                    if agent["status"] not in TERMINAL:
                        group.create_task(self.branch(run, agent, ai, reactor, group))
            nodes = [n for a in run["agents"] for n in a["nodes"]]
            if run.get("error") in BLOCK:
                raise RuntimeError(run["error"])
            if not any(n.get("observation") for n in nodes):
                raise RuntimeError(next((a["error"] for a in run["agents"] if a.get("error")), "no_evidence"))
            emit(run, "synthesis.started")
            run["report"] = await ai.synthesize(run["scene"], profile, run["agents"])
            if any(n.get("lighting") for n in nodes):
                run["report"]["limitations"].append(
                    "The visibility retry used simulated lower exposure, not a calibrated measure of light.")
            if run.get("baseline_id"):
                run["report"]["comparison"] = compare(run["original_samples"], run)
                run["report"]["baseline_id"] = run["baseline_id"]
            elif any(n.get("observation", {}).get("valid") for n in nodes):
                emit(run, "layout.started")
                try:
                    run["layout"] = await prepare_layout(ai, base, run)
                except Exception as exc:
                    run["layout"] = {"error": safe_error(exc)}
                run["report"]["layout"] = run["layout"]
                emit(run, "layout.completed")
            save(base / "final_report.json", run["report"])
            emit(run, "synthesis.completed")
            run["status"] = ("partial" if any(a["status"] != "completed" for a in run["agents"])
                             else "completed")
            emit(run, "run.completed")
        except asyncio.CancelledError:
            for agent in run["agents"]:
                if agent["status"] not in TERMINAL | {"failed"}:
                    agent["status"] = "cancelled"
                    for node in agent["nodes"]:
                        if not node.get("observation"):
                            node.update(status="cancelled", decision="CANCELLED")
            run["status"] = "cancelled"
            emit(run, "run.cancelled")
            raise
        except Exception as exc:
            run.update(status="failed", error=safe_error(exc))
            emit(run, "run.failed")

    def fork(self, run, parent, node, checkpoint, ai, reactor, group):
        if parent.get("parent_id") or run.get("baseline_id") or not group:
            return
        def normalized(goal):
            return " ".join(re.findall(r"\w+", goal.casefold()))
        suggestions = node["observation"].get("follow_ups", [])
        if run.get("demo_path"):
            if parent["id"] != "daily_routine" or not checkpoint:
                return
            evidence = node["observation"]["evidence"]
            suggestions = [dict(goal=TV, time=evidence[-1]["time"] if evidence else 0,
                                reason="Daily Routine continues toward the phone. This path explores sitting on the sofa to watch TV instead.")]
        for suggestion in suggestions:
            children = [a for a in run["agents"] if a.get("parent_id") == parent["id"]]
            goal = suggestion["goal"].strip()
            if (len(children) >= 2 or not goal or not suggestion["reason"].strip()
                    or INCIDENT.search(goal) or any(normalized(a["objective"]) == normalized(goal)
                                                    for a in run["agents"])):
                continue
            child = dict(id=f'{parent["id"]}_side{len(children)+1}', parent_id=parent["id"],
                         origin_id=node["id"], fork_time=suggestion["time"], reason=suggestion["reason"],
                         checkpoint_id=checkpoint and checkpoint["id"], objective=goal,
                         nodes=[], status="pending")
            run["agents"].append(child)
            self.store.emit(run, "agent.forked", agent_id=child["id"], node_id=node["id"])
            group.create_task(self.branch(run, child, ai, reactor, group))

    async def branch(self, run, agent, ai, reactor, group=None):
        aid = agent["id"]
        base = self.store.base / run["id"]
        history = agent["nodes"]
        root = agent.get("parent_id", aid)
        limit = 3 if root != aid else run["depth_limit"]
        scene = run["scene"]
        inherited = []
        if root != aid:
            parent = next(a for a in run["agents"] if a["id"] == root)
            for item in parent["nodes"]:
                inherited.append(item)
                if item["id"] == agent["origin_id"]:
                    break
            scene = {**scene, "objectives": {**scene["objectives"], root: agent["objective"]},
                     "investigation": agent["reason"]}
        node = None

        def emit(kind, **fields):
            self.store.emit(run, kind, agent_id=aid, node_id=node and node["id"], **fields)

        def notify(event, **fields):
            if event == "generation.submitting":
                if run.get("error") in BLOCK:
                    raise RuntimeError(run["error"])
                if root != aid and agent.get("attempts", 0) >= 3:
                    raise RuntimeError("attempt_limit")
                limit = settings.max_total_simulations
                if limit and run["attempts"] >= limit:
                    raise RuntimeError("attempt_limit")
                agent["attempts"] = agent.get("attempts", 0) + 1
                run["attempts"] += 1
            if event == "generation.retry":
                node.setdefault("retries", []).append(fields)
            node.update(fields)
            node["status"] = {"generation.submitted": "queued", "generation.running": "running"}.get(
                event, "submitting")
            emit(event, **fields)

        try:
            agent["status"] = "planning"
            emit("agent.started")
            while True:
                if run.get("error") in BLOCK:
                    raise RuntimeError(run["error"])
                pending = history and not history[-1].get("observation")
                prior = history[:-1] if pending else history[:]
                context = inherited + prior
                checkpoint = next((n for n in reversed(context) if safe_frame(n.get("observation", {}))), None)
                index = len(prior) + 1
                folder = base / aid / f"step_{index:03}"
                node = history[-1] if pending else None
                if not pending:
                    if index > limit or (root != aid and agent.get("attempts", 0) >= 3):
                        break
                    agent["status"] = "planning"
                    emit("agent.planning")
                    folder.mkdir(parents=True, exist_ok=True)
                    plan_path = folder / "prompt.json"
                    plan = read(plan_path) if plan_path.exists() else await ai.plan(
                        scene, run["profile"], root, context)
                    if run["mode"] == "live" and any(
                        n["prompt"].strip().casefold() == plan["prompt"].strip().casefold()
                        and n["parent_id"] == (checkpoint and checkpoint["id"])
                        and n.get("lighting") == plan.get("lighting")
                        for n in prior if root != "visibility" or checkpoint
                    ):
                        agent["error"] = "repeated_plan"
                        break
                    # Cached, unsent plans from older builds must also meet the minimum.
                    plan["seconds"] = max(10, min(15, plan["seconds"]))
                    save(plan_path, plan)
                    source = (base / checkpoint["path"] / "last_frame.png" if checkpoint
                              else base / "environment.png")
                    if root == "visibility" and not checkpoint and context and run["mode"] == "live":
                        # If the model ignored dusk, simulate lower exposure in just this branch.
                        # Preserve all spatial landmarks and require confirmation in the video.
                        await asyncio.to_thread(subprocess.run, [
                            "ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(source),
                            "-vf", "lutrgb=r=val*0.34:g=val*0.39:b=val*0.50", "-frames:v", "1",
                            str(folder/"input.png")], check=True, timeout=30)
                        plan["lighting"] = "Simulated low exposure (FFmpeg), not a measured light level"
                        save(plan_path, plan)
                    else:
                        shutil.copyfile(source, folder / "input.png")
                    node = dict(id=f"{aid}-{index}", path=folder.relative_to(base).as_posix(),
                                parent_id=checkpoint and checkpoint["id"], status="submitting",
                                raw=False, **plan)
                    history.append(node)
                    emit("node.created")
                node.update(error=None, decision=None)
                agent["status"] = "generating"
                media = folder / "media.json"
                if media.exists():
                    if "generation_id" not in node and (folder / "initial.jsonl").exists():
                        for line in (folder / "initial.jsonl").read_text().splitlines():
                            item = json.loads(line)
                            notify(item.pop("event"), **item)
                    meta = read(media)
                else:
                    if (not node.get("generation_id") and not (folder/"generation_id.txt").exists()
                            and not (folder/"submission.pending").exists() and not 10 <= node["seconds"] <= 15):
                        node["seconds"] = 12
                        save(folder/"prompt.json", {**read(folder/"prompt.json"), "seconds": 12})
                    meta = await reactor.generate(folder, node["prompt"], node["seconds"], notify,
                                                  node.get("generation_id"), node["raw"])
                    save(media, meta)
                url = f"/api/runs/{run['id']}/media/{node['path']}/"
                node.update(**meta, status="generated", video_url=url+"output.mp4",
                            frame_url=url+"last_frame.png")
                emit("generation.completed")
                node["status"] = agent["status"] = "observing"
                emit("observation.started")
                path = folder / "observation.json"
                obs = read(path) if path.exists() else await ai.observe(
                    folder, node["duration"], scene, run["profile"], root, context)
                save(path, obs)
                decision = obs["decision"]
                if decision not in {"COMPLETE", "INCONCLUSIVE"}:
                    repeated = sum(n["observation"].get("next_action") == obs["next_action"]
                                   for n in prior[-2:]) == 2 and obs["next_action"]
                    exhausted = artifact_budget_spent(prior, obs)
                    if repeated or exhausted or index >= limit:
                        decision = "INCONCLUSIVE"
                        obs["decision_reason"] += (" Stopped after one artifact retry." if exhausted
                                                   else " Stopped at repetition or depth limit.")
                        save(path, obs)
                node.update(observation=obs, decision=decision,
                            status="completed" if obs["valid"] else "invalid")
                save(folder / "decision.json", dict(decision=decision, reason=obs["decision_reason"]))
                emit("observation.completed")
                if obs["valid"] and run.get("error") not in BLOCK:
                    self.fork(run, agent, node, node if safe_frame(obs) else checkpoint, ai, reactor, group)
                if decision in {"COMPLETE", "INCONCLUSIVE"}:
                    break
                agent["status"] = "continuing"
                emit("agent.continuing")
            agent["status"] = "completed" if node and node["decision"] == "COMPLETE" else "inconclusive"
            emit("agent.completed")
        except Exception as exc:
            error = safe_error(exc)
            if error in BLOCK:
                run["error"] = error
            if node and not node.get("observation"):
                node.update(status="failed", error=error, decision="FAILED")
            agent.update(status="failed", error=error)
            emit("agent.failed", error=error)

