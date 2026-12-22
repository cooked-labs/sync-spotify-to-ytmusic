from pathlib import Path
import subprocess
import sys

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent.parent


def main() -> int:
    for script_name in ("run_sync.py", "retry_failed_ytmusic.py"):
        script_path = SCRIPTS_DIR / script_name
        result = subprocess.run([sys.executable, str(script_path)], cwd=str(REPO_ROOT))
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
