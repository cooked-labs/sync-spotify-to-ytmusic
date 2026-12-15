import os
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
LOG_DIR = REPO_ROOT / "log"
MANUAL_FAILED_FILE = Path(
    os.environ.get("YTMUSIC_MANUAL_FAILED_FILE", LOG_DIR / "ytmusic_manual.txt")
)


def main() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    MANUAL_FAILED_FILE.write_text("", encoding="utf-8")
    print(f"Cleared manual error file (blank): {MANUAL_FAILED_FILE}")


if __name__ == "__main__":
    main()
