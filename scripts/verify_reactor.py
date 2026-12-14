"""Public GET only. Never attach a key to the pricing request."""
import httpx
from backend.app.core.config import settings


def check():
    if (settings.reactor_base_url.rstrip("/") != "https://api.reactor.inc"
            or settings.reactor_model != "reactor/fast-pan2" or not settings.reactor_api_key):
        raise SystemExit("Check Reactor configuration")
    try:
        response = httpx.get("https://api.reactor.inc/pricing", timeout=15)
        print("Public pricing HTTP", response.status_code, "authentication untested")
        response.raise_for_status()
        matches = [m for m in response.json()["models"] if "fast-pan2" in str(m).lower()]
        print("Matching catalog entries:", len(matches))
        for model in matches:
            print("Published USD/sec field:", model.get("rate", {}).get("amount_per_sec_usd"))
    except Exception as error:
        raise SystemExit(type(error).__name__) from None


if __name__ == "__main__":
    check()
