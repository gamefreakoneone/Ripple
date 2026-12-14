"""Ripple local API. Use one worker so submission pacing is shared by all runs."""
import asyncio
import base64
from contextlib import asynccontextmanager
from io import BytesIO
import logging
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from PIL import Image, ImageOps

from .core.config import ROOT, settings
from .engine import Engine
from .models.simulation import RunRequest, Upload, Retest
from .store import Store

origins = {f"http://{host}:{port}" for host in ("localhost", "127.0.0.1")
           for port in (settings.backend_port, settings.frontend_port)}


def normalize(data):
    try:
        header, encoded = data.split(",", 1)
        if header not in {f"data:image/{kind};base64" for kind in ("png", "jpeg", "webp")}:
            raise ValueError
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > 16 * 1024**2:
            raise ValueError
        with Image.open(BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as im:
            if im.width * im.height > 32000000:
                raise ValueError
            frame = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (1248, 704))
            frame.info.clear()
            out = BytesIO()
            frame.save(out, "PNG")
            return out.getvalue()
    except (ValueError, OSError, Image.DecompressionBombError, SyntaxError):
        raise HTTPException(422, "Use PNG, JPEG or WebP up to 16 MiB and 32 megapixels.") from None


@asynccontextmanager
async def lifespan(app):
    global db, engine
    db = Store(app.state.root)
    engine = Engine(db)
    try:
        yield
    finally:
        pending = list(engine.tasks.values())
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        db.db.close()


app = FastAPI(title="Ripple", lifespan=lifespan)
app.state.root = None
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.headers.get("origin") and request.headers["origin"] not in origins:
        return JSONResponse({"detail": "Local workspace only"}, status_code=403)
    if request.method == "POST" and not request.headers.get("content-type","").startswith("application/json"):
        return JSONResponse({"detail": "JSON required"}, status_code=415)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Check the profile, image and run options."}, status_code=422)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api/providers")
async def providers():
    return dict(demo_version=3, clip_seconds=[10,15], artifact_retries=1, daily_routine_side="sofa_tv",
                reactor=bool(settings.reactor_api_key), gemini=bool(settings.gemini_api_key),
                models=[settings.reactor_model, settings.gemini_model, settings.gemini_reasoning_model],
                depth=settings.max_agent_depth, cap=settings.max_total_simulations,
                image_model=settings.gemini_image_model, check="configuration only", mock_only=settings.mock_mode)


@app.post("/api/environments")
async def upload(body: Upload):
    image = await asyncio.to_thread(normalize, body.image)
    uid = uuid4().hex
    uploads = db.base.parent / "uploads"
    uploads.mkdir(exist_ok=True)
    (uploads / (uid + ".png")).write_bytes(image)
    return dict(environment_id=uid)


@app.post("/api/runs")
async def create(body: RunRequest):
    existing = db.get(body.idempotency_key, True)
    if existing:
        return existing
    if body.mode == "live" and (settings.mock_mode or not settings.gemini_api_key or not settings.reactor_api_key):
        raise HTTPException(409, "Live mode is unavailable. Check provider settings.")
    if body.image:
        image = await asyncio.to_thread(normalize, body.image)
    elif body.environment_id:
        path = db.base.parent / "uploads" / (body.environment_id + ".png")
        if not path.is_file():
            raise HTTPException(404, "Unknown image")
        image = path.read_bytes()
    else:
        image = (ROOT / "assets/scenes/living-room-pan2.png").read_bytes()
    return db.get(body.idempotency_key, True) or engine.start(
        body.profile, body.mode, image, body.idempotency_key)


@app.get("/api/runs")
async def history():
    return db.history()


def require(rid):
    run = db.get(rid)
    if not run:
        raise HTTPException(404, "Unknown investigation")
    return run


@app.post("/api/runs/{rid}/layout")
async def layout_only(rid: str, clear_doorway: bool = False, review_seq: int | None = None):
    run = require(rid)
    refine = (clear_doorway and run.get("layout", {}).get("url") and run["mode"] == "live"
              and (db.base/rid/"layout_changes.json").is_file())
    review = review_seq is not None
    if review and (review_seq != run["seq"] or clear_doorway or run["mode"] != "live"):
        raise HTTPException(409, "Select the current live report for review.")
    if rid in engine.tasks or (run.get("layout", {}).get("url") and not refine and not review):
        return run
    if (run.get("saved_demo") or run.get("baseline_id") or run["status"] not in {"completed", "partial"}
            or not (run.get("report") or {}).get("findings")):
        raise HTTPException(409, "Select a finished investigation with recommendations.")
    if run["mode"] == "live" and (settings.mock_mode or not settings.gemini_api_key):
        raise HTTPException(409, "Live image editing is unavailable.")
    engine.launch_layout(run, refine=refine, review=review)
    return run


@app.post("/api/runs/{rid}/retest")
async def retest(rid: str, body: Retest):
    source = require(rid)
    token = "retest-" + rid + "-" + body.idempotency_key
    existing = db.get(token, True)
    if existing:
        return existing
    path = db.base / rid / "proposed.png"
    if (source.get("baseline_id") or source["status"] not in {"completed", "partial"}
            or not source.get("layout", {}).get("url") or source["layout"].get("draft") or not path.is_file()):
        raise HTTPException(409, "No verified proposed layout available.")
    if source["mode"] == "live" and (settings.mock_mode or not settings.gemini_api_key
                                    or not settings.reactor_api_key):
        raise HTTPException(409, "Live mode is unavailable.")
    goals = {a["id"]: a["objective"] for a in source["agents"] if a["id"] in body.goals}
    return engine.start(source["profile"], source["mode"], path.read_bytes(), token,
                        baseline=source, goals=goals)


@app.get("/api/runs/{rid}")
async def status(rid: str):
    return require(rid)


@app.post("/api/runs/{rid}/cancel")
async def cancel(rid: str):
    require(rid)
    task = engine.tasks.get(rid)
    if task:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    return require(rid)


@app.post("/api/runs/{rid}/resume")
async def resume(rid: str):
    run = require(rid)
    if run.get("saved_demo"):
        raise HTTPException(409, "This demonstration is archived. Start a new investigation.")
    if run["status"] not in {"running", "completed"} and rid not in engine.tasks:
        if run["mode"] == "live" and settings.mock_mode:
            raise HTTPException(409, "Live mode is unavailable.")
        engine.resume(run)
    return run


@app.get("/api/runs/{rid}/agents")
async def agents(rid: str):
    return require(rid)["agents"]


@app.get("/api/runs/{rid}/nodes")
async def nodes(rid: str):
    return [n for a in require(rid)["agents"] for n in a["nodes"]]


@app.get("/api/runs/{rid}/report")
async def report(rid: str):
    result = require(rid).get("report")
    if not result:
        raise HTTPException(404, "Report pending")
    return result


@app.get("/api/runs/{rid}/media/{name:path}")
async def media(rid: str, name: str):
    run = require(rid)
    paths = {"environment.png"}
    if run.get("layout", {}).get("url"):
        paths.add("proposed.png")
    for a in run["agents"]:
        for n in a["nodes"]:
            paths.update(n["path"]+"/"+leaf for leaf in ("input.png","output.mp4","last_frame.png"))
    if name in paths:
        root = (db.base/rid).resolve()
        path = (root/name).resolve()
        if path.is_relative_to(root) and path.is_file():
            return FileResponse(path)
    raise HTTPException(404, "Media unavailable")


@app.get("/api/runs/{rid}/replay")
async def replay(rid: str):
    require(rid)
    return JSONResponse(list(db.events(rid)))


@app.websocket("/api/runs/{rid}/ws")
async def events(ws: WebSocket, rid: str, after: int = 0):
    if (ws.headers.get("origin") and ws.headers["origin"] not in origins) or not db.get(rid):
        return await ws.close(code=1008)
    await ws.accept()
    try:
        while True:
            for event in list(db.events(rid, after)):
                await ws.send_json(event)
                after = event["seq"]
            if db.get(rid)["status"] != "running":
                return await ws.close()
            try:
                await asyncio.wait_for(ws.receive_text(), .35)
            except TimeoutError:
                pass
    except (WebSocketDisconnect, OSError):
        pass


if __name__ == "__main__":
    logging.getLogger("google_genai").setLevel(logging.ERROR)
    uvicorn.run(app, host="127.0.0.1", port=settings.backend_port)

