# Spotify to YouTube Music Migration

A pair of Python + Playwright scripts that scrape track links from a Spotify playlist or Liked Songs list and add/verify those songs in a YouTube Music library via a remote-debugging Chrome session.

Disclaimer: This is an unofficial tool built for users who already have active Spotify and YouTube Music accounts and want to transfer or sync their tracks between them. It is not affiliated with, endorsed by, or officially supported by Spotify or Google/YouTube.

## Repository Structure

```text
.
├── scripts/
│   ├── generate_spotify_list.py
│   ├── add_to_ytmusic.py
│   └── run_sync.py
├── log/
│   └── .gitkeep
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

### Run Everything at Once
From the repository root, run:
```bash
python scripts/run_sync.py
```
This runs `scripts/generate_spotify_list.py` first to write `log/spotify_tracks.txt`, and then automatically runs `scripts/add_to_ytmusic.py` if tracks were found.

### Run Individual Scripts
You can also run each script directly from the repository root:
- **Scrape Spotify tracks only:**
  ```bash
  python scripts/generate_spotify_list.py
  ```
- **Sync to YouTube Music only:**
  ```bash
  python scripts/add_to_ytmusic.py
  ```

## What to Do at Each Step

1. **Chrome & Spotify login:** The script reuses an existing Chrome remote debugging session on port `9222` or launches Chrome with a persistent profile in `chrome_debug/`. Log into Spotify in that window and open your Liked Songs or target playlist.
2. **Press ENTER to scrape:** Once the tracks are visible on screen, press **ENTER** in the terminal so `generate_spotify_list.py` can scroll through the list and save ordered track URLs to `log/spotify_tracks.txt`.
3. **YouTube Music sign-in:** `add_to_ytmusic.py` opens or focuses `https://music.youtube.com/`. Sign into your YouTube Music account if needed, then press **ENTER** in the terminal to start processing tracks.
4. **Library check & song matching:** For each track, the script checks the **LIBRARY** tab first (scrolling through results), switches back to **YT MUSIC** and filters by **Songs** if not already present, checks the top 3 results for both song and artist matches, and saves matching tracks.

## Log & State Files (`log/`)

- `log/spotify_tracks.txt`: Scraped Spotify track URLs in order.
- `log/ytmusic_progress.txt`: Working queue ordered in reverse scraped order (oldest-first) so the first scraped Spotify song is added last on YouTube Music, recreating your library add history; interrupted runs resume where they left off (removed automatically once all tracks finish).
- `log/ytmusic_failed.txt`: Tracks skipped or unmatched after checking the top results.

## Environment Variables

You can override default paths and ports if needed:
- `CHROME_DEBUG_PORT` (default: `9222`)
- `YTMUSIC_USER_DATA_DIR` (default: `<repo_root>/chrome_debug`)
- `SPOTIFY_TRACKS_FILE` (default: `<repo_root>/log/spotify_tracks.txt`)
- `YTMUSIC_PROGRESS_FILE` (default: `<repo_root>/log/ytmusic_progress.txt`)
- `YTMUSIC_FAILED_FILE` (default: `<repo_root>/log/ytmusic_failed.txt`)
