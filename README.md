# Spotify to YouTube Music Migration

A set of Python + Playwright scripts that scrape track links from a Spotify playlist or Liked Songs list, add/verify those songs in a YouTube Music library via a remote-debugging Chrome session, and automatically retry failed matches.

> **Disclaimer:** This is an unofficial tool built for users who already have active Spotify and YouTube Music accounts and want to transfer or sync their tracks between them. It is not affiliated with, endorsed by, or officially supported by Spotify or Google/YouTube.

## Repository Structure

```text
.
├── scripts/
│   ├── generate_spotify_list.py
│   ├── add_to_ytmusic.py
│   ├── retry_failed_ytmusic.py
│   ├── clear_manual_errors.py
│   ├── clear_logs.py
│   ├── run_sync.py
│   └── run_sync_with_retry.py
├── log/
│   ├── .gitkeep
│   └── ytmusic_manual.txt
├── requirements.txt
├── .gitignore
├── LICENSE
└── README.md
```

## Setup

1. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Install Playwright's browser binaries if you haven't already:
   ```bash
   playwright install
   ```

## How to Run

### Run Full Sync + Automatic Error Retries (Recommended)
From the repository root, run:
```bash
python scripts/run_sync_with_retry.py
```
This runs `scripts/run_sync.py` (scraping Spotify into `log/spotify_tracks.txt` and syncing into YouTube Music checking the top 3 results) and then automatically runs `scripts/retry_failed_ytmusic.py` (3 retry passes checking up to the top 10 search results).

### Run Initial Sync Only (Unchanged)
```bash
python scripts/run_sync.py
```

### Run Retry Failed Tracks Only
If you already have failed entries in `log/ytmusic_failed.txt` and only want to run the 3-pass retry workflow:
```bash
python scripts/retry_failed_ytmusic.py
```
- Runs up to **3 passes** over `log/ytmusic_failed.txt`, checking the **first 10 search results** (after checking the **LIBRARY** tab).
- Removes tracks from `log/ytmusic_failed.txt` as soon as they succeed, or replaces the entry with the newest error if they fail again.
- After all 3 passes finish, moves any tracks that still had no search match into `log/ytmusic_manual.txt` and prints a copy-pasteable list of songs in the terminal so you can add them manually in YouTube Music.

### Clear the Manual Error File
To reset `log/ytmusic_manual.txt` back to a blank file:
```bash
python scripts/clear_manual_errors.py
```

### Clear All Log & State Files
To clear all generated runtime logs and checkpoints inside `log/` (preserving `log/.gitkeep` and resetting `log/ytmusic_manual.txt` to a blank file):
```bash
python scripts/clear_logs.py
```

### Run Individual Base Scripts
- **Scrape Spotify tracks only:**
  ```bash
  python scripts/generate_spotify_list.py
  ```
- **Sync to YouTube Music only (top 3 results):**
  ```bash
  python scripts/add_to_ytmusic.py
  ```

## What to Do at Each Step

1. **Chrome & Spotify login:** The script reuses an existing Chrome remote debugging session on port `9222` or launches Chrome with a persistent profile in `chrome_debug/`. Log into Spotify in that window and open your Liked Songs or target playlist.
2. **Press ENTER to scrape:** Once the tracks are visible on screen, press **ENTER** in the terminal so `generate_spotify_list.py` can scroll through the list and save ordered track URLs to `log/spotify_tracks.txt`.
3. **YouTube Music sign-in:** `add_to_ytmusic.py` opens or focuses `https://music.youtube.com/`. Sign into your YouTube Music account if needed, then press **ENTER** in the terminal to start processing tracks.
4. **Library check, song matching & automatic page refresh:**
   - For each track, the script checks the **LIBRARY** tab first (scrolling through results), switches back to **YT MUSIC** and filters by **Songs** if not already present, checks the top 3 results (or top 10 during `retry_failed_ytmusic.py`) for both song and artist matches, and saves matching tracks.
   - If the YouTube Music page times out or stalls during a long run, both `add_to_ytmusic.py` and `retry_failed_ytmusic.py` automatically reload the YouTube Music tab and retry the current track.

## Log & State Files (`log/`)

- `log/spotify_tracks.txt`: Scraped Spotify track URLs in order.
- `log/ytmusic_progress.txt`: Working queue ordered in reverse scraped order (oldest-first) so the first scraped Spotify song is added last on YouTube Music, recreating your library add history; interrupted runs resume where they left off (removed automatically once all tracks finish).
- `log/ytmusic_failed.txt`: Tracks skipped or unmatched during initial sync or retries (entries are removed when retried successfully or replaced with the latest error).
- `log/ytmusic_retry_progress.txt`: Temporary checkpoint file tracking progress within an active retry pass (removed automatically when a pass completes).
- `log/ytmusic_manual.txt`: Blank file created/maintained by the scripts that collects songs still unmatched after all 3 retry passes for easy copy-paste manual searching in YouTube Music.

## Environment Variables

You can override default paths and ports if needed:
- `CHROME_DEBUG_PORT` (default: `9222`)
- `YTMUSIC_USER_DATA_DIR` (default: `<repo_root>/chrome_debug`)
- `SPOTIFY_TRACKS_FILE` (default: `<repo_root>/log/spotify_tracks.txt`)
- `YTMUSIC_PROGRESS_FILE` (default: `<repo_root>/log/ytmusic_progress.txt`)
- `YTMUSIC_FAILED_FILE` (default: `<repo_root>/log/ytmusic_failed.txt`)
- `YTMUSIC_RETRY_PROGRESS_FILE` (default: `<repo_root>/log/ytmusic_retry_progress.txt`)
- `YTMUSIC_MANUAL_FAILED_FILE` (default: `<repo_root>/log/ytmusic_manual.txt`)