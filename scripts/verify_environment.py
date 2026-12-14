"""Run from the repository root with conda run -n Ripple python -m scripts.verify_environment."""
import os
from importlib.metadata import version
from pathlib import Path
import shutil
import subprocess
import sys

from dotenv import dotenv_values
from backend.app.core.config import ROOT, settings, local


def check():
    prefix = Path(sys.prefix)
    if prefix.name != "Ripple" or os.getenv("CONDA_DEFAULT_ENV") != "Ripple" or sys.version_info[:2] != (3, 11):
        raise SystemExit("Use Conda Ripple with Python 3.11")
    print("Ripple", sys.version.split()[0])
    for line in (ROOT / "requirements.txt").read_text().splitlines():
        package, pinned = line.split("==")
        name = package.split("[")[0]
        if version(name) != pinned:
            raise SystemExit(f"Version mismatch: {name}")
    for tool in ("ffmpeg", "ffprobe"):
        path = shutil.which(tool)
        if not path or not Path(path).resolve().is_relative_to(prefix.resolve()):
            raise SystemExit(f"Missing Ripple {tool}")
        print(subprocess.check_output([path, "-version"], text=True).splitlines()[0])
    defaults = dotenv_values(ROOT / ".env.example")
    missing = [k for k in defaults if not os.getenv(k, local.get(k))]
    changed = [k for k, v in defaults.items() if v and os.getenv(k, local.get(k)) != v]
    print("Missing names:", missing, "Overrides:", changed)
    if missing or any(not getattr(settings, k.lower()) for k in defaults if k.endswith("_KEY")):
        raise SystemExit("Incomplete configuration")
    subprocess.run([sys.executable, "-m", "pip", "check"], check=True)


if __name__ == "__main__":
    check()
