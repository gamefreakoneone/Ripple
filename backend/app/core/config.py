from pathlib import Path
import os

from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr

ROOT = Path(__file__).resolve().parents[3]
local = dotenv_values(ROOT / ".env")
# Migrate the exact bundled Phase 1.5 preset in memory, preserving the user's file.
legacy = dict(MAX_AGENT_DEPTH="3", MAX_CONCURRENT_SIMULATIONS="2",
              MAX_TOTAL_SIMULATIONS="12", MAX_RETRIES="1")
if all(local.get(k) == v for k, v in legacy.items()):
    local.update(MAX_AGENT_DEPTH="8", MAX_CONCURRENT_SIMULATIONS="4",
                 MAX_TOTAL_SIMULATIONS="0", MAX_RETRIES="3")


class Settings(BaseModel, hide_input_in_errors=True):
    reactor_api_key: SecretStr | None = None
    reactor_base_url: str = "https://api.reactor.inc"
    reactor_model: str = "reactor/fast-pan2"

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-4-hydrogen"
    gemini_reasoning_model: str = "gemini-4-neon"
    gemini_image_model: str = "gemini-3.1-flash-image"
    gemini_video_fps: int = 4
    gemini_review_fps: int = 12

    max_agent_depth: int = Field(8, ge=1)
    max_concurrent_simulations: int = Field(4, ge=1)
    max_total_simulations: int = Field(0, ge=0)
    simulation_duration_seconds: int = Field(12, ge=5, le=20)
    max_retries: int = Field(3, ge=0)

    storage_backend: str = "local"
    output_dir: str = "outputs/runs"
    database_url: str = "sqlite:///outputs/ripple.db"

    backend_port: int = 8000
    frontend_port: int = 5173
    debug: bool = True
    mock_mode: bool = False


settings = Settings(**{key: os.getenv(key.upper()) or local.get(key.upper())
                       for key in Settings.model_fields if os.getenv(key.upper()) or local.get(key.upper())})
