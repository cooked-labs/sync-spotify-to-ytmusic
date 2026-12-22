import os
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent.parent
LOG_DIR = Path(os.environ.get("LOG_DIR", REPO_ROOT / "log"))
MANUAL_FAILED_FILE = Path(
    os.environ.get("YTMUSIC_MANUAL_FAILED_FILE", LOG_DIR / "ytmusic_manual.txt")
)


def clear_manual_errors(manual_file: Path = MANUAL_FAILED_FILE) -> None:
    manual_file.parent.mkdir(parents=True, exist_ok=True)
    manual_file.write_text("", encoding="utf-8")
    print(f"Cleared manual errors file: {manual_file}")


if __name__ == "__main__":
    clear_manual_errors()
