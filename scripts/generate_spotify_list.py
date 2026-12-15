import os
from pathlib import Path
import re
import subprocess
import time

from playwright.sync_api import sync_playwright
import requests

# Path to Chrome on Windows (automatically checks standard install locations)
CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
]

# Saves your login session here so you stay logged in for future runs
SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
LOG_DIR = REPO_ROOT / "log"
USER_DATA_DIR = Path(os.environ.get("YTMUSIC_USER_DATA_DIR", REPO_ROOT / "chrome_debug"))
DEBUG_PORT = int(os.environ.get("CHROME_DEBUG_PORT", "9222"))
START_URL = "https://spotify.com"
OUTPUT_FILE = Path(os.environ.get("SPOTIFY_TRACKS_FILE", LOG_DIR / "spotify_tracks.txt"))


def find_chrome() -> str:
    for path_str in CHROME_PATHS:
        candidate = Path(path_str)
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError("Could not find chrome.exe in standard Windows folders.")


def is_cdp_reachable(port: int) -> bool:
    try:
        resp = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def ensure_chrome_running(start_url: str = START_URL) -> None:
    if is_cdp_reachable(DEBUG_PORT):
        print(f"Reusing existing Chrome debug session on port {DEBUG_PORT}.")
        return

    chrome_exe = find_chrome()
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    print("Launching Chrome...")
    subprocess.Popen([
        chrome_exe,
        f"--remote-debugging-port={DEBUG_PORT}",
        f"--user-data-dir={USER_DATA_DIR}",
        start_url,
    ])

    for _ in range(20):
        if is_cdp_reachable(DEBUG_PORT):
            return
        time.sleep(0.5)
    raise RuntimeError("Chrome launched, but the remote debugging port did not respond in time.")


def get_expected_count(page):
    try:
        header_text = page.locator("main").inner_text(timeout=3000)
        match = re.search(r"([\d,]+)\s+songs?", header_text, re.IGNORECASE)
        if match:
            return int(match.group(1).replace(",", ""))
    except Exception:
        pass
    return None


def scrape_any_playlist():
    ensure_chrome_running(START_URL)

    print("\n1. Log into Spotify in the Chrome window that just opened (if not already logged in).")
    print("2. Navigate to Liked Songs or ANY playlist and wait for the tracks to appear.")
    input("3. Press ENTER here in the terminal once the songs are visible...")

    with sync_playwright() as p:
        # Connect to the Chrome instance (existing or newly launched)
        browser = p.chromium.connect_over_cdp(f"http://localhost:{DEBUG_PORT}")
        context = browser.contexts[0]

        page = None
        for tab in context.pages:
            if "open.spotify.com" in tab.url:
                page = tab
                break

        if not page:
            print("Could not find an open Spotify tab! Make sure open.spotify.com is open.")
            return []

        page.bring_to_front()
        print(f"\nConnected to: {page.url}")

        expected_total = get_expected_count(page)
        if expected_total:
            print(f"Detected {expected_total} total songs in this list.")
        else:
            print("Could not read exact song count from header; using end-of-list detection.")

        # Get window dimensions via JS since viewport_size is None over CDP
        dimensions = page.evaluate("() => ({ width: window.innerWidth, height: window.innerHeight })")
        width = dimensions["width"]
        height = dimensions["height"]

        # Position mouse over the tracklist pane so wheel scrolling targets the right area
        page.mouse.move(width * 0.6, height * 0.6)

        track_links = []
        seen_links = set()
        stagnant_scrolls = 0

        while True:
            previous_count = len(track_links)

            hrefs = page.eval_on_selector_all(
                "a[href*='/track/']", "elements => elements.map(e => e.href)"
            )

            for href in hrefs:
                clean_url = href.split("?")[0]
                if clean_url not in seen_links:
                    seen_links.add(clean_url)
                    track_links.append(clean_url)

            if expected_total:
                print(f"Progress: {len(track_links)} / {expected_total} tracks collected...", end="\r")
                if len(track_links) >= expected_total:
                    print(f"\nCollected all {len(track_links)} tracks!")
                    break
            else:
                print(f"Collected {len(track_links)} tracks so far...", end="\r")

            if len(track_links) == previous_count:
                stagnant_scrolls += 1
                time.sleep(1.5)
                if stagnant_scrolls >= 6:
                    print(f"\nReached the bottom of the list! Total collected: {len(track_links)}")
                    break
            else:
                stagnant_scrolls = 0

            scroll_step = int(height * 0.75)
            page.mouse.wheel(0, scroll_step)
            time.sleep(0.6)

        return track_links


if __name__ == "__main__":
    links = scrape_any_playlist()

    if links:
        OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            for link in links:
                f.write(link + "\n")
        print(f"Saved {len(links)} links to {OUTPUT_FILE}.")
