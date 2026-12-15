import os
from pathlib import Path
import subprocess
import sys

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
LOG_DIR = REPO_ROOT / "log"
SCRAPER_SCRIPT = SCRIPTS_DIR / "generate_spotify_list.py"
YTMUSIC_SCRIPT = SCRIPTS_DIR / "add_to_ytmusic.py"
TRACKS_FILE = Path(os.environ.get("SPOTIFY_TRACKS_FILE", LOG_DIR / "spotify_tracks.txt"))


def run_step(script_path: Path) -> None:
    if not script_path.exists():
        raise FileNotFoundError(f"Could not find script: {script_path}")
    print(f"\n=== Running {script_path.name} ===")
    result = subprocess.run([sys.executable, str(script_path)], cwd=str(REPO_ROOT))
    if result.returncode != 0:
        raise RuntimeError(f"{script_path.name} exited with code {result.returncode}")


def main() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    run_step(SCRAPER_SCRIPT)

    if not TRACKS_FILE.exists() or not TRACKS_FILE.read_text(encoding="utf-8-sig").strip():
        print(f"No tracks found in {TRACKS_FILE}; skipping YouTube Music migration.")
        return

    run_step(YTMUSIC_SCRIPT)


if __name__ == "__main__":
    main()
