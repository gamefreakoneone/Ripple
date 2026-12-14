from pathlib import Path
import subprocess
from PIL import Image


def check():
    folder = Path(__file__).resolve().parents[1] / "assets" / "scenes"
    for name in ("original", "pan2"):
        path = folder / f"living-room-{name}.png"
        with Image.open(path) as image:
            image.load()
            if image.format != "PNG" or (name == "pan2" and image.size != (1248, 704)):
                raise SystemExit("Unexpected image format or dimensions")
            size = "%dx%d" % image.size
        probe = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(path)], text=True)
        if probe.strip() != size:
            raise SystemExit("FFprobe disagrees with Pillow")
        print(name, size)


if __name__ == "__main__":
    check()
