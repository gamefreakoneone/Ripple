"""Optional one-shot paid probes, deliberately separate from verification."""
import argparse
import base64
import logging

import httpx
from google import genai
from google.genai import types

from backend.app.core.config import ROOT, settings


def submit(provider):
    image = (ROOT / "assets/scenes/living-room-pan2.png").read_bytes()
    if provider == "gemini":
        options = types.HttpOptions(base_url="https://generativelanguage.googleapis.com",
                                    retry_options=types.HttpRetryOptions(attempts=1))
        with genai.Client(vertexai=False, api_key=settings.gemini_api_key.get_secret_value(),
                          http_options=options) as client:
            response = client.interactions.create(
                model="gemini-4-hydrogen",
                input=[{"type": "image", "data": base64.b64encode(image).decode(),
                        "mime_type": "image/png"},
                       {"type": "text", "text": "Describe the entrance in one sentence."}],
            )
            print("Response text present:", bool(response.output_text))
        return

    receipt = ROOT / "outputs/reactor-probe-id.txt"
    receipt.parent.mkdir(exist_ok=True)
    headers = {"Authorization": "Bearer " + settings.reactor_api_key.get_secret_value()}
    base = "https://api.reactor.inc"
    with receipt.open("x", encoding="utf-8") as record, httpx.Client(timeout=30) as client:
        upload = client.post(base + "/files", headers=headers, json={
            "name": "room.png", "size": len(image), "mime_type": "image/png",
        }).raise_for_status().json()
        url = httpx.URL(upload["presigned_url"])
        if url.scheme != "https":
            raise ValueError("Expected HTTPS")
        client.put(url, content=image, headers={"Content-Type": "image/png"}).raise_for_status()
        job = client.post(base + "/generations", headers=headers, json={
            "model": "reactor/fast-pan2",
            "input": {"starting_frame": upload["file_id"], "seconds": 5,
                      "prompt": "Fixed elevated camera. The closed wooden door opens. "
                                "A 78-year-old Indian grandfather recovering from hip surgery "
                                "enters cautiously on two aluminium underarm crutches."},
        }).raise_for_status().json()
        record.write(job["id"])
        print("Generation submitted. ID saved under outputs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("provider", choices=["reactor", "gemini"])
    parser.add_argument("--approve-paid", action="store_true", required=True)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        submit(args.provider)
    except Exception as error:
        raise SystemExit(f"{type(error).__name__}: check provider status before retrying") from None
