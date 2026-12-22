import os
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent.parent
LOG_DIR = Path(os.environ.get("LOG_DIR", REPO_ROOT / "log"))
MANUAL_FAILED_FILE = Path(
    os.environ.get("YTMUSIC_MANUAL_FAILED_FILE", LOG_DIR / "ytmusic_manual.txt")
)


def clear_logs(log_dir: Path = LOG_DIR, manual_file: Path = MANUAL_FAILED_FILE) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    removed = 0
    for item in log_dir.iterdir():
        if item.name == ".gitkeep":
            continue
        if item.is_file() or item.is_symlink():
            item.unlink()
            removed += 1
    manual_file.write_text("", encoding="utf-8")
    print(f"Cleared {removed} log/state file(s) in {log_dir} and reset {manual_file.name}.")


if __name__ == "__main__":
    clear_logs()
