"""Read-only Gemini Developer API discovery. Never log provider bodies or exceptions."""
import logging
from google import genai
from google.genai import types
from backend.app.core.config import settings


def check():
    logging.disable(logging.CRITICAL)
    if not settings.gemini_api_key:
        raise SystemExit("Missing GEMINI_API_KEY")
    for fps in (settings.gemini_video_fps, settings.gemini_review_fps):
        if not 0 < fps <= 24:
            raise SystemExit("Invalid sampling target")
        types.VideoMetadata(fps=fps)
    print("SDK video metadata accepted both sampling targets")
    wanted = {"gemini-4-hydrogen", "gemini-4-neon"}
    if {settings.gemini_model, settings.gemini_reasoning_model} != wanted:
        print("Configured model names differ from requested pair")
    wanted.add(settings.gemini_image_model)
    try:
        with genai.Client(vertexai=False, api_key=settings.gemini_api_key.get_secret_value(),
                          http_options=types.HttpOptions(timeout=20000,
                          base_url="https://generativelanguage.googleapis.com")) as client:
            models = {m.name.removeprefix("models/"): m for m in client.models.list() if m.name}
        for name in sorted(wanted):
            model = models.get(name)
            print(name, "listed" if model else "absent")
            if model:
                print("Input / output limits", model.input_token_limit, model.output_token_limit)
        if wanted - models.keys():
            print("Other listed candidates:", sorted(n for n in models if n.startswith("gemini-")
                  and ("flash" in n or "pro" in n))[:15])
            raise SystemExit("Configured models incomplete")
    except Exception as error:
        code = getattr(error, "code", None)
        raise SystemExit(f"Discovery failed: {type(error).__name__} {code if isinstance(code, int) else ''}") from None


if __name__ == "__main__":
    check()
