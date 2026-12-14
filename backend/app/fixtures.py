"""Offline UI fixtures. The video is a still with a cyan test bar, never live evidence."""
import asyncio
import hashlib
import shutil
import subprocess
from .store import save
from .reactor import validate_media

OBJECTIVES = dict(mobility="Explore the route to seating", visibility="Check access to a light at dusk",
                  accessibility="Investigate reach to storage", daily_routine="Approach the telephone")


def encode(folder, seconds):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-loop", "1",
                    "-threads", "1", "-filter_threads", "1", "-i",
                    str(folder/"input.png"), "-vf",
                    "drawbox=x=0:y=ih-10:w=iw:h=10:c=cyan:t=fill,crop=iw:ih",
                    "-t", str(seconds), "-r", "24", "-c:v", "libx264", "-threads", "2", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", str(folder/"output.mp4")], check=True, timeout=60)
    return validate_media(folder, seconds)


class Fixtures:
    def __init__(self):
        self.cache = {}
        self.lock = asyncio.Lock()

    async def scene(self, image, profile):
        await asyncio.sleep(.3)
        return dict(objectives=OBJECTIVES)

    async def plan(self, scene, profile, agent_id, history):
        await asyncio.sleep(.3)
        return dict(action="Check final frame" if history else "Inspect starting view",
                    prompt="Mock playback fixture for " + agent_id, seconds=12)

    async def generate(self, folder, prompt, seconds, notify, generation_id, raw):
        notify("generation.submitting")
        notify("generation.submitted", generation_id="mock-" + folder.parent.name + folder.name)
        notify("generation.running")
        save(folder/"request.json", {"mock": True})
        key = seconds, hashlib.sha256((folder/"input.png").read_bytes()).digest()
        async with self.lock:
            if key not in self.cache:
                self.cache[key] = (folder, await asyncio.to_thread(encode, folder, seconds))
            source, meta = self.cache[key]
            if source != folder:
                for name in ("last_frame.png", "output.mp4"):
                    shutil.copyfile(source/name, folder/name)
        save(folder/"result.json", meta)
        return meta

    async def observe(self, folder, duration, scene, profile, agent_id, history):
        await asyncio.sleep(.4)
        done = bool(history)
        fork = agent_id == "visibility" and not done
        return dict(follow_ups=[dict(goal="Mock alternative route", time=2.5,
                    reason="Test a side path from this frame. No real observations.")] if fork else [],
                    reliability="reliable", checkpoint_safe=True,
                    summary="Mock continuation from the preceding frame." if done else
                    "Mock camera test. This is a still image.", valid=True,
                    evidence=[dict(time=2.5, text="Mock timestamp", difficulty="possible" if fork else
                                   "observed" if scene.get("investigation") else "none")], artifacts=[],
                    uncertainties=["No simulated person in mock mode."],
                    decision="COMPLETE" if done else "CONTINUE",
                    next_action="" if done else "Inspect the next frame",
                    decision_reason="Playback test complete." if done else "Exercise continuation.")

    async def synthesize(self, scene, profile, agents):
        return dict(summary="Local mock playback test. No environment assessment was performed.",
                    model="Mock", findings=[dict(title=a["objective"], detail="Mock timestamp check",
                    recommendation="Inspect the playback marker.", priority="Low",
                    refs=[dict(agent_id=a["id"], node_id=n["id"], time=2.5)]) for a in agents
                    for n in a["nodes"][-1:] if n.get("observation")],
                    successes=[], uncertainties=[], limitations=["Static test footage only."],
                    conclusions={a["id"]: "Mock playback " + a["status"] for a in agents})

