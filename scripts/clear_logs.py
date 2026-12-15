import os
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
LOG_DIR = REPO_ROOT / "log"

# Preserve repository-tracked placeholder/blank files
PRESERVE_FILES = {".gitkeep", "ytmusic_manual.txt"}

# Also remove any files pointed to by custom env overrides if inside LOG_DIR
ENV_OVERRIDE_VARS = (
    "SPOTIFY_TRACKS_FILE",
    "YTMUSIC_PROGRESS_FILE",
    "YTMUSIC_FAILED_FILE",
    "YTMUSIC_RETRY_PROGRESS_FILE",
)


def main() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    removed = 0

    for item in LOG_DIR.iterdir():
        if not item.is_file():
            continue
        if item.name in PRESERVE_FILES:
            continue
        item.unlink()
        print(f"Removed: {item}")
        removed += 1

    for var in ENV_OVERRIDE_VARS:
        custom = os.environ.get(var)
        if custom:
            custom_path = Path(custom)
            if custom_path.exists() and custom_path.is_file() and custom_path.name not in PRESERVE_FILES:
                custom_path.unlink()
                print(f"Removed ({var}): {custom_path}")
                removed += 1

    # Reset ytmusic_manual.txt to blank without deleting the tracked file
    manual_path = Path(os.environ.get("YTMUSIC_MANUAL_FAILED_FILE", LOG_DIR / "ytmusic_manual.txt"))
    manual_path.parent.mkdir(parents=True, exist_ok=True)
    manual_path.write_text("", encoding="utf-8")

    print(f"Done. Removed {removed} log/state file(s) from {LOG_DIR} (preserved .gitkeep and blank ytmusic_manual.txt).")


if __name__ == "__main__":
    main()
