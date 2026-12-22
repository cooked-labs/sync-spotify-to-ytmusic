# Spotify to YouTube Music Migration

A set of Python + Playwright scripts that scrape track links from a Spotify playlist or Liked Songs list, add/verify those songs in a YouTube Music library via a remote-debugging Chrome session, and automatically retry failed matches.

> **Disclaimer:** This is an unofficial tool built for users who already have active Spotify and YouTube Music accounts and want to transfer or sync their tracks between them. It is not affiliated with, endorsed by, or officially supported by Spotify or Google/YouTube.

## Repository Structure

```text
.
├── scripts/
│   ├── docker/
│   │   ├── run_docker.sh
│   │   ├── run_docker_add_to_ytmusic.sh
│   │   ├── run_docker_retry_ytmusic.sh
│   │   ├── run_docker_clear_logs.sh
│   │   ├── run_docker_clear_manual_errors.sh
│   ├── powershell/
│   │   ├── run_add_to_ytmusic.ps1
│   │   └── run_clear_logs.ps1
│   │   └── run_clear_manual_error_log.ps1
│   │   └── run_full_sync.ps1
│   │   └── run_retry_ytmusic.ps1
│   └── local/
│       ├── generate_spotify_list.py
│       ├── add_to_ytmusic.py
│       ├── retry_failed_ytmusic.py
│       ├── clear_manual_errors.py
│       ├── clear_logs.py
│       ├── run_sync.py
│       └── run_sync_with_retry.py
├── log/
│   ├── .gitkeep
├── Dockerfile
├── .dockerignore
├── .github/workflows/release-image.yml
├── requirements.txt
├── .gitignore
├── LICENSE
└── README.md
```

> **Note on Branches:** On `main`, `scripts/local/*.py` serves as the Python automation worker layer executed inside the Docker container. The legacy PowerShell-native local workflow is preserved on the `local` branch.

## Option A: Run Locally (No Docker Image Required) [`local` branch]

1. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Install Playwright's browser binaries if you haven't already:
   ```bash
   playwright install
   ```
3. Run the full sync + 3-pass retry workflow:
   ```bash
   python scripts/local/run_sync_with_retry.py
   ```

## Option B: Run via Pre-Built Docker Image (GHCR) [`main` branch]

If you prefer not to install Python/Playwright dependencies locally, pull the release image from GitHub Container Registry using the helper scripts in `scripts/docker/` (or the Windows PowerShell wrappers in `scripts/powershell/`).

The browser-backed Docker scripts automatically check whether Chrome is already listening on port `9222` and launch Chrome on your host with `--remote-debugging-port=9222` and `--user-data-dir="<repo_root>/chrome_debug"` if it isn't running yet. (Set `START_CHROME=0` if you prefer to launch Chrome yourself.)

### Windows (PowerShell Wrapper)

If you are on Windows and prefer running from PowerShell instead of opening Git Bash directly, use the wrappers in `scripts/powershell/`. They require **Git for Windows** (`bash.exe`) and **Docker Desktop** on the host machine and automatically resolve the repository root dynamically (no hardcoded host paths).

- **Run the `:latest` release image (pulls latest):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\scripts\powershell\run_full_sync.ps1
  ```

*(If your PowerShell execution policy allows local unsigned scripts, you can run `.\scripts\powershell\run_full_sync.ps1` directly without `-ExecutionPolicy Bypass`.)*

### Linux / macOS / Git Bash

Linux and macOS users can run the `.sh` scripts in `scripts/docker/` directly. No separate Linux wrapper scripts are needed.

1. Make the Docker helper scripts executable (first time only on macOS/Linux/Git Bash):
   ```bash
   chmod +x scripts/docker/*.sh
   ```
2. Run the workflow you need from the repository root:
   - **Full sync + 3-pass retry:** `./scripts/docker/run_docker.sh`
   - **Add to YouTube Music only:** `./scripts/docker/run_docker_add_to_ytmusic.sh`
   - **Retry failed tracks (3 passes) only:** `./scripts/docker/run_docker_retry_ytmusic.sh`
   - **Clear all logs:** `./scripts/docker/run_docker_clear_logs.sh`
   - **Clear manual error list:** `./scripts/docker/run_docker_clear_manual_errors.sh`
   - **Build & smoke-test image locally:** `./scripts/docker/test_docker_local.sh`

You can override `IMAGE`, `CHROME_DEBUG_HOST`, `CHROME_DEBUG_PORT`, `LOG_DIR`, set `PULL=0` to skip `docker pull`, or set `START_CHROME=0` to disable automatic Chrome launching.

## How to Run

### 1. Run Full Sync + Automatic Error Retries (Recommended)
- **Windows PowerShell (Docker):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\scripts\powershell\run_full_sync.ps1
  ```
- **Linux / macOS / Git Bash (Docker):**
  ```bash
  ./scripts/docker/run_docker.sh
  ```
- **Local Python:**
  ```bash
  python scripts/local/run_sync_with_retry.py
  ```
This runs `scripts/local/run_sync.py` (scraping Spotify into `log/spotify_tracks.txt` and syncing into YouTube Music checking the top 3 results) and then automatically runs `scripts/local/retry_failed_ytmusic.py` (3 retry passes checking up to the top 10 search results).

### 2. Run Add to YouTube Music Only
- **Local Python:**
  ```bash
  python scripts/local/add_to_ytmusic.py
  ```
- **Docker:**
  ```bash
  ./scripts/docker/run_docker_add_to_ytmusic.sh
  ```

### 3. Run Retry Failed Tracks Only (3 Passes)
If you already have failed entries in `log/ytmusic_failed.txt` and only want to run the 3-pass retry workflow:
- **Local Python:**
  ```bash
  python scripts/local/retry_failed_ytmusic.py
  ```
- **Docker:**
  ```bash
  ./scripts/docker/run_docker_retry_ytmusic.sh
  ```
- Runs up to **3 passes** over `log/ytmusic_failed.txt`, checking the **first 10 search results** (after checking the **LIBRARY** tab).
- Removes tracks from `log/ytmusic_failed.txt` as soon as they succeed, or replaces the entry with the newest error if they fail again.
- After all 3 passes finish, moves any tracks that still had no search match into `log/ytmusic_manual.txt` and prints a copy-pasteable list of songs in the terminal so you can add them manually in YouTube Music.

### Utility Scripts
- **Scrape Spotify tracks only:**
  ```bash
  python scripts/local/generate_spotify_list.py
  ```
- **Run initial sync only (without retry passes):**
  ```bash
  python scripts/local/run_sync.py
  ```
- **Clear the manual error file (`log/ytmusic_manual.txt`):**
  - Local: `python scripts/local/clear_manual_errors.py`
  - Docker: `./scripts/docker/run_docker_clear_manual_errors.sh`
- **Clear all log & state files in `log/` (preserving `log/.gitkeep` and blank `log/ytmusic_manual.txt`):**
  - Local: `python scripts/local/clear_logs.py`
  - Docker: `./scripts/docker/run_docker_clear_logs.sh`

## Log & State Files (`log/`)

- `log/spotify_tracks.txt`: Scraped Spotify track URLs in order.
- `log/ytmusic_progress.txt`: Working queue ordered in reverse scraped order (oldest-first) so the first scraped Spotify song is added last on YouTube Music, recreating your library add history; interrupted runs resume where they left off (removed automatically once all tracks finish).
- `log/ytmusic_failed.txt`: Tracks skipped or unmatched during initial sync or retries (entries are removed when retried successfully or replaced with the latest error).
- `log/ytmusic_retry_progress.txt`: Temporary checkpoint file tracking progress within an active retry pass (removed automatically when a pass completes).
- `log/ytmusic_manual.txt`: Blank file created/maintained by the scripts that collects songs still unmatched after all 3 retry passes for easy copy-paste manual searching in YouTube Music.

## Environment Variables

You can override default paths and ports if needed:
- `IMAGE` (default: `ghcr.io/cooked-labs/sync-spotify-to-ytmusic:latest` in `run_docker.sh` / `run_full_sync.ps1`)
- `PULL` (default: `1`; set to `0` to skip `docker pull`)
- `START_CHROME` (default: `1`; set to `0` in Docker scripts to skip auto-launching Chrome on the host)
- `CHROME_DEBUG_HOST` (default: `127.0.0.1`; set to `host.docker.internal` when running in Docker against a host Chrome session)
- `CHROME_DEBUG_PORT` (default: `9222`)
- `YTMUSIC_USER_DATA_DIR` (default: `<repo_root>/chrome_debug`)
- `SPOTIFY_TRACKS_FILE` (default: `<repo_root>/log/spotify_tracks.txt`)
- `YTMUSIC_PROGRESS_FILE` (default: `<repo_root>/log/ytmusic_progress.txt`)
- `YTMUSIC_FAILED_FILE` (default: `<repo_root>/log/ytmusic_failed.txt`)
- `YTMUSIC_RETRY_PROGRESS_FILE` (default: `<repo_root>/log/ytmusic_retry_progress.txt`)
- `YTMUSIC_MANUAL_FAILED_FILE` (default: `<repo_root>/log/ytmusic_manual.txt`)