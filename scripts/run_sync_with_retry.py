from pathlib import Path
import subprocess
import sys

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
RUN_SYNC_SCRIPT = SCRIPTS_DIR / "run_sync.py"
RETRY_SCRIPT = SCRIPTS_DIR / "retry_failed_ytmusic.py"


def run_step(script_path: Path) -> None:
    if not script_path.exists():
        raise FileNotFoundError(f"Could not find script: {script_path}")
    print(f"\n=== Running {script_path.name} ===")
    result = subprocess.run([sys.executable, str(script_path)], cwd=str(REPO_ROOT))
    if result.returncode != 0:
        raise RuntimeError(f"{script_path.name} exited with code {result.returncode}")


def main() -> None:
    run_step(RUN_SYNC_SCRIPT)
    run_step(RETRY_SCRIPT)


if __name__ == "__main__":
    main()
