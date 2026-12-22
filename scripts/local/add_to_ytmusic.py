import os
from pathlib import Path
import re
import subprocess
import time

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
import requests

CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
]

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent.parent
LOG_DIR = REPO_ROOT / "log"
USER_DATA_DIR = Path(os.environ.get("YTMUSIC_USER_DATA_DIR", REPO_ROOT / "chrome_debug"))
CHROME_DEBUG_HOST = os.environ.get("CHROME_DEBUG_HOST", "127.0.0.1")
DEBUG_PORT = int(os.environ.get("CHROME_DEBUG_PORT", "9222"))
CDP_URL = os.environ.get("CDP_URL", f"http://{CHROME_DEBUG_HOST}:{DEBUG_PORT}").rstrip("/")
YTMUSIC_URL = 'https://music.youtube.com/'


def find_chrome() -> str:
    for path_str in CHROME_PATHS:
        candidate = Path(path_str)
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError("Could not find chrome.exe in standard Windows folders.")


def _cdp_version_request(host: str, port: int, timeout: float):
    import urllib.request
    url = f"http://{host}:{port}/json/version"
    req = urllib.request.Request(url, headers={"Host": f"localhost:{port}"})
    return urllib.request.urlopen(req, timeout=timeout)


def is_cdp_reachable(port: int = DEBUG_PORT) -> bool:
    import urllib.error
    try:
        with _cdp_version_request(CHROME_DEBUG_HOST, port, 2.0) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def _cleanup_stale_singleton_locks(user_data_dir: Path) -> None:
    if os.name == "nt":
        try:
            res = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq chrome.exe"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if "chrome.exe" in (res.stdout or "").lower():
                return
        except Exception:
            pass
    else:
        try:
            res = subprocess.run(
                ["pgrep", "-f", "chrome"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if res.returncode == 0:
                return
        except Exception:
            pass

    for lock_file in user_data_dir.glob("Singleton*"):
        try:
            lock_file.unlink(missing_ok=True)
        except Exception:
            pass


def ensure_chrome_running(start_url: str = YTMUSIC_URL) -> None:
    if is_cdp_reachable(DEBUG_PORT):
        print(f"Reusing existing Chrome debug session at {CDP_URL}.")
        return
    if CHROME_DEBUG_HOST not in ("127.0.0.1", "localhost", "host.docker.internal"):
        raise RuntimeError(
            f"Remote Chrome CDP not reachable at {CDP_URL}. "
            f"Launch Chrome on the host with --remote-debugging-port={DEBUG_PORT} first."
        )
    if CHROME_DEBUG_HOST == "host.docker.internal":
        # Inside Docker, host Chrome is started by the wrapper script; re-check loopback if local
        raise RuntimeError(
            f"Remote Chrome CDP not reachable at {CDP_URL}. "
            f"Launch Chrome on the host with --remote-debugging-port={DEBUG_PORT} first."
        )

    chrome_exe = find_chrome()
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    _cleanup_stale_singleton_locks(USER_DATA_DIR)
    print("Launching Chrome...")
    popen_kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
    else:
        popen_kwargs["start_new_session"] = True
    subprocess.Popen([
        chrome_exe,
        f"--remote-debugging-port={DEBUG_PORT}",
        f"--user-data-dir={USER_DATA_DIR}",
        "--no-first-run",
        "--no-default-browser-check",
        start_url,
    ], **popen_kwargs)

    for _ in range(40):
        if is_cdp_reachable(DEBUG_PORT):
            return
        time.sleep(0.5)
    raise RuntimeError("Chrome launched, but the remote debugging port did not respond in time.")

SOURCE_FILE = Path(os.environ.get("SPOTIFY_TRACKS_FILE", LOG_DIR / "spotify_tracks.txt"))
PROGRESS_FILE = Path(os.environ.get("YTMUSIC_PROGRESS_FILE", LOG_DIR / "ytmusic_progress.txt"))
FAILED_FILE = Path(os.environ.get("YTMUSIC_FAILED_FILE", LOG_DIR / "ytmusic_failed.txt"))


def prepare_progress_file(source_path: Path, progress_path: Path) -> list[str]:
    """Copy source list to a working progress file if one isn't already in progress."""
    if progress_path.exists():
        existing = [
            line.strip()
            for line in progress_path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
        if existing:
            print(f"Resuming existing progress file: {progress_path} ({len(existing)} tracks remaining)")
            return existing

    if not source_path.exists():
        raise FileNotFoundError(f"Could not find input file: {source_path}")

    links = [
        line.strip()
        for line in source_path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    links.reverse()
    write_lines_atomically(progress_path, links)
    print(f"Created working progress copy (oldest-first / reverse scraped order): {progress_path} ({len(links)} tracks)")
    return links


def write_lines_atomically(target_path: Path, lines: list[str]) -> None:
    """Write via a temp file and replace so a crash mid-write won't corrupt progress."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = target_path.with_suffix(target_path.suffix + ".tmp")
    content = "\n".join(lines) + ("\n" if lines else "")
    temp_path.write_text(content, encoding="utf-8")
    os.replace(temp_path, target_path)


def append_failed_track(failed_path: Path, entry: str) -> None:
    failed_path.parent.mkdir(parents=True, exist_ok=True)
    with failed_path.open("a", encoding="utf-8") as f:
        f.write(entry.strip() + "\n")


def resolve_track_query(item: str) -> str:
    """Extract just '<Song Title> - <Primary Artist>' from a Spotify track URL."""
    cleaned = item.strip()
    if not cleaned.startswith(("http://", "https://")):
        return cleaned

    try:
        resp = requests.get(cleaned, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        title_tag = soup.find("title")
        if title_tag and title_tag.text:
            raw_title = title_tag.text.strip()
            raw_title = re.sub(r"\s*[-|]\s*Spotify\s*$", "", raw_title, flags=re.IGNORECASE).strip()

            match = re.match(
                r"^(?P<song>.+?)(?:\s*-\s*[^|]+?)?\s+(?:song\s+and\s+lyrics|and\s+lyrics|song,\s*lyrics(?:,\s*and\s*music\s*video)?|lyrics|song)(?:\s+by\s+|\s+)(?P<artists>.+)$",
                raw_title,
                flags=re.IGNORECASE,
            )

            if match:
                song = match.group("song").strip(" -–—")
                song = re.sub(r"\s*\([^)]*\)\s*", " ", song).strip(" -–—")

                artists_part = match.group("artists").strip()
                primary_artist = re.split(
                    r"\s*(?:,|&|\bfeat\.?\b|\bft\.?\b)\s*",
                    artists_part,
                    maxsplit=1,
                    flags=re.IGNORECASE,
                )[0].strip()

                query = re.sub(r"\s+", " ", f"{song} - {primary_artist}").strip()
                if query:
                    return query

            fallback = re.sub(r"\s+", " ", raw_title).strip()
            if fallback:
                return fallback
    except requests.RequestException as exc:
        print(f"  Warning: could not fetch Spotify page ({exc}). Falling back to URL.")

    return cleaned


def refresh_ytmusic_page(page, reason: str = "") -> None:
    """Reload YouTube Music and wait for the nav bar / search box to become ready."""
    msg = f" ({reason})" if reason else ""
    print(f"  Refreshing YouTube Music tab{msg}...")
    try:
        page.keyboard.press("Escape")
    except Exception:
        pass

    try:
        page.reload(wait_until="domcontentloaded", timeout=25000)
    except Exception:
        page.goto(YTMUSIC_URL, wait_until="domcontentloaded", timeout=25000)

    search_box = page.locator("ytmusic-search-box").first
    search_box.wait_for(state="visible", timeout=20000)
    time.sleep(1.5)


def is_page_unresponsive_or_timed_out(page) -> bool:
    """Detect common YouTube Music stall/error states or missing search box."""
    try:
        search_box = page.locator("ytmusic-search-box").first
        if search_box.count() == 0 or not search_box.is_visible():
            return True

        body_text = (page.locator("body").inner_text(timeout=2000) or "").lower()
        error_markers = (
            "something went wrong",
            "no internet connection",
            "try again",
            "this site can’t be reached",
            "this site can't be reached",
            "aw, snap!",
        )
        return any(marker in body_text for marker in error_markers)
    except Exception:
        return True


def find_library_menu_item(page):
    """Locate the menu item in the open YouTube Music menu that saves/removes library items."""
    menu_items = page.locator(
        "ytmusic-menu-popup-renderer ytmusic-toggle-menu-service-item-renderer, "
        "ytmusic-menu-popup-renderer ytmusic-menu-service-item-renderer"
    )
    count = menu_items.count()
    for i in range(count):
        item = menu_items.nth(i)
        if not item.is_visible():
            continue
        label = " ".join(item.inner_text().split())
        if "library" in label.lower():
            return item, label

    fallback = page.locator(
        'xpath=//*[@id="items"]/ytmusic-toggle-menu-service-item-renderer[1]'
    ).first
    fallback.wait_for(state="visible", timeout=8000)
    label = " ".join(fallback.inner_text().split())
    return fallback, label


def normalize_for_match(text: str) -> str:
    """Normalize text for loose song-title comparison (lowercase, no punctuation/extra spaces)."""
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def split_query_song_and_artist(query: str) -> tuple[str, str]:
    """Split '<Song> - <Artist>' into (song, artist) if present."""
    if " - " in query:
        song_part, artist_part = query.split(" - ", 1)
        return song_part.strip(), artist_part.strip()
    return query.strip(), ""


def song_matches_target(result_text: str, expected_song: str) -> bool:
    """Return True if the search result title reasonably matches the expected song name."""
    norm_result = normalize_for_match(result_text)
    norm_song = normalize_for_match(expected_song)
    if not norm_song or not norm_result:
        return False

    if norm_song in norm_result:
        return True

    song_words = [w for w in norm_song.split() if len(w) > 1]
    if not song_words:
        return False
    matched_words = sum(1 for w in song_words if w in norm_result)
    return (matched_words / len(song_words)) >= 0.7


def row_matches_song(row, expected_song: str, expected_artist: str = "") -> tuple[bool, str]:
    """Check whether a row's text/title matches the expected song and (when given) artist."""
    try:
        row_text = " ".join(row.inner_text().split())
    except Exception:
        return False, ""

    if not row_text:
        return False, ""

    title_el = row.locator("yt-formatted-string.title, .title, a").first
    try:
        title_text = " ".join(title_el.inner_text().split()) if title_el.count() > 0 else row_text
    except Exception:
        title_text = row_text

    song_ok = song_matches_target(title_text, expected_song) or song_matches_target(row_text, expected_song)
    if not song_ok:
        return False, title_text

    if expected_artist:
        norm_row = normalize_for_match(row_text)
        norm_artist = normalize_for_match(expected_artist)
        artist_words = [w for w in norm_artist.split() if len(w) > 1]
        artist_ok = bool(norm_artist) and (
            norm_artist in norm_row
            or (artist_words and all(w in norm_row for w in artist_words))
        )
        if not artist_ok:
            return False, title_text

    return True, title_text


def is_song_in_library_results(page, expected_song: str, expected_artist: str = "", max_scrolls: int = 8) -> str | None:
    """Scan all visible Library search results (scrolling down) for a matching song."""
    seen_texts = set()

    for _ in range(max_scrolls + 1):
        rows = page.locator("ytmusic-responsive-list-item-renderer")
        count = rows.count()

        for i in range(count):
            row = rows.nth(i)
            try:
                if not row.is_visible():
                    continue
                row_full = " ".join(row.inner_text().split())
                if not row_full or row_full in seen_texts:
                    continue
                seen_texts.add(row_full)

                matched, matched_label = row_matches_song(row, expected_song, expected_artist)
                if matched:
                    return matched_label or row_full
            except Exception:
                continue

        if max_scrolls <= 0:
            break

        before_len = len(seen_texts)
        page.mouse.wheel(0, 700)
        time.sleep(0.8)

        if len(seen_texts) == before_len:
            time.sleep(0.6)
            rows_after = page.locator("ytmusic-responsive-list-item-renderer")
            any_new = False
            for j in range(rows_after.count()):
                r = rows_after.nth(j)
                try:
                    if r.is_visible():
                        t = " ".join(r.inner_text().split())
                        if t and t not in seen_texts:
                            any_new = True
                            break
                except Exception:
                    continue
            if not any_new:
                break

    return None


def get_top_visible_rows(page, limit: int = 3):
    """Return up to `limit` visible song/result rows in display order, scrolling if needed."""
    rows = page.locator("ytmusic-responsive-list-item-renderer")
    selected = []
    seen_indices = set()

    for _ in range(4):
        count = rows.count()
        for i in range(count):
            if i in seen_indices:
                continue
            row = rows.nth(i)
            try:
                if row.is_visible():
                    seen_indices.add(i)
                    selected.append(row)
                    if len(selected) >= limit:
                        return selected
            except Exception:
                continue

        if len(selected) >= limit or count <= len(seen_indices):
            break
        page.mouse.wheel(0, 600)
        time.sleep(0.6)

    return selected


def click_filter_by_name(page, pattern: str, timeout_sec: float = 10.0) -> bool:
    """Click a visible top tab (YT MUSIC / LIBRARY) or filter chip (Songs) matching `pattern`."""
    candidates = page.locator(
        "tp-yt-paper-tab, "
        "paper-tab, "
        "[role='tab'], "
        "ytmusic-chip-cloud-renderer a, "
        "ytmusic-chip-cloud-renderer button, "
        "ytmusic-chip-cloud-renderer yt-chip-cloud-chip-renderer, "
        "#chips a, #chips button, "
        "yt-chip-cloud-chip-renderer, "
        "ytmusic-search-page button, "
        "ytmusic-search-page a"
    )
    regex = re.compile(pattern, re.IGNORECASE)
    deadline = time.time() + timeout_sec

    while time.time() < deadline:
        count = candidates.count()
        for i in range(count):
            el = candidates.nth(i)
            try:
                if not el.is_visible():
                    continue

                text = " ".join((el.inner_text() or "").split())
                if not text:
                    text = " ".join(((el.text_content() or "")).split())
                aria = (el.get_attribute("aria-label") or "").strip()
                title_attr = (el.get_attribute("title") or "").strip()

                if not (
                    regex.search(text)
                    or regex.search(aria)
                    or regex.search(title_attr)
                ):
                    continue

                box = el.bounding_box()
                if box and box["width"] > 350:
                    continue

                el.evaluate(
                    "node => node.scrollIntoView({ behavior: 'instant', block: 'nearest', inline: 'center' })"
                )
                time.sleep(0.2)
                el.click(timeout=5000)
                time.sleep(2.0)
                return True
            except Exception:
                continue
        time.sleep(0.35)

    return False


def open_menu_for_row(page, row) -> None:
    """Hover a song row and click its three-dot menu button."""
    row.evaluate("node => node.scrollIntoView({ behavior: 'instant', block: 'center' })")
    time.sleep(0.2)
    row.hover(timeout=3000)
    time.sleep(0.4)
    row_menu = row.locator("ytmusic-menu-renderer").first
    if row_menu.count() > 0:
        btn = row_menu.locator("button, yt-icon-button, #button").first
        target = btn if btn.count() > 0 else row_menu
        target.click(timeout=5000)
        time.sleep(1.0)
        return
    raise RuntimeError("Could not find menu button on matching song row.")


def wait_for_search_results_or_refresh(page, query: str) -> None:
    """Wait for search tabs/rows to load; if the page stalls/times out, refresh and re-submit."""
    for attempt in range(2):
        deadline = time.time() + 12.0
        while time.time() < deadline:
            has_rows = page.locator("ytmusic-responsive-list-item-renderer").count() > 0
            has_tabs = page.locator("tp-yt-paper-tab, [role='tab'], yt-chip-cloud-chip-renderer").count() > 0
            if has_rows or has_tabs:
                return
            time.sleep(0.4)

        if attempt == 0:
            refresh_ytmusic_page(page, reason="search results timed out")
            search_box = page.locator(
                'xpath=//*[@id="layout"]/ytmusic-nav-bar/div[2]/ytmusic-search-box/div/div[1]'
            ).first
            search_box.click(timeout=8000)
            time.sleep(0.4)
            search_input = page.locator("ytmusic-search-box input").first
            if search_input.count() > 0:
                search_input.fill("")
                search_input.fill(query)
                search_input.press("Enter")
            else:
                page.keyboard.type(query)
                page.keyboard.press("Enter")
            time.sleep(2.5)


def add_single_song_to_ytmusic(page, query: str, max_results: int = 3) -> tuple[bool, str]:
    """Check LIBRARY across all results, then check first `max_results` Songs results & save matching song."""
    expected_song, expected_artist = split_query_song_and_artist(query)

    if is_page_unresponsive_or_timed_out(page):
        refresh_ytmusic_page(page, reason="page unresponsive before search")

    search_box = page.locator(
        'xpath=//*[@id="layout"]/ytmusic-nav-bar/div[2]/ytmusic-search-box/div/div[1]'
    ).first
    search_box.click(timeout=8000)
    time.sleep(0.4)

    search_input = page.locator("ytmusic-search-box input").first
    if search_input.count() > 0:
        search_input.fill("")
        search_input.fill(query)
        search_input.press("Enter")
    else:
        page.keyboard.type(query)
        page.keyboard.press("Enter")

    time.sleep(2.5)
    wait_for_search_results_or_refresh(page, query)

    # 1. Check the LIBRARY top tab across all loaded/scrolled results first
    print("  Checking 'LIBRARY' tab...")
    if click_filter_by_name(page, r"\blibrary\b", timeout_sec=6.0):
        print("  Selected filter: 'LIBRARY'")
        matched_lib = is_song_in_library_results(page, expected_song, expected_artist)
        if matched_lib:
            clear_search_box(page)
            return True, f"already in library (matched '{matched_lib}')"

        # Click the YT MUSIC top tab again to bring back the Songs filter chip
        if not click_filter_by_name(page, r"\bYT\s*MUSIC\b|\ball\b", timeout_sec=6.0):
            search_input = page.locator("ytmusic-search-box input").first
            if search_input.count() > 0:
                search_input.fill("")
                search_input.fill(query)
                search_input.press("Enter")
                time.sleep(2.0)
    else:
        print("  'LIBRARY' tab not found for this query; going straight to 'Songs'.")

    # 2. Switch to the Songs filter chip
    if click_filter_by_name(page, r"\bsongs?\b", timeout_sec=8.0):
        print("  Selected filter: 'Songs'")
    else:
        print("  Warning: 'Songs' filter did not appear; checking current results.")

    # 3. Inspect up to the first `max_results` visible song results and save the first song+artist match
    top_rows = get_top_visible_rows(page, limit=max_results)
    if not top_rows:
        clear_search_box(page)
        return False, f"no song rows found for '{expected_song}'"

    mismatched_titles = []
    for idx, row in enumerate(top_rows, start=1):
        matched, result_title = row_matches_song(row, expected_song, expected_artist=expected_artist)
        if not matched:
            mismatched_titles.append(result_title or f"row #{idx}")
            continue

        open_menu_for_row(page, row)
        lib_item, label = find_library_menu_item(page)
        lower_label = label.lower()

        if any(phrase in lower_label for phrase in ("remove from library", "saved to library", "in library")):
            page.keyboard.press("Escape")
            time.sleep(0.5)
            clear_search_box(page)
            return True, f"already in library on result #{idx} ('{result_title}')"

        if "save to library" in lower_label or "add to library" in lower_label or not lower_label:
            lib_item.click()
            time.sleep(1.5)
            clear_search_box(page)
            return True, f"saved to library from result #{idx} ('{result_title}')"

        page.keyboard.press("Escape")
        time.sleep(0.5)
        clear_search_box(page)
        return False, f"unexpected library menu item on result #{idx}: '{label}'"

    clear_search_box(page)
    return False, f"no song/artist match in first {len(top_rows)} results for '{query}' (saw: {mismatched_titles})"


def clear_search_box(page) -> None:
    try:
        clear_btn = page.locator(
            "ytmusic-search-box #clear-button, ytmusic-search-box button[aria-label*='Clear']"
        ).first
        if clear_btn.count() > 0 and clear_btn.is_visible():
            clear_btn.click(timeout=3000)
            time.sleep(0.5)
    except Exception:
        pass


def process_song_with_page_recovery(page, query: str, max_results: int = 3) -> tuple[bool, str]:
    """Run add_single_song_to_ytmusic, refreshing the page once if a timeout/UI error occurs."""
    try:
        return add_single_song_to_ytmusic(page, query, max_results=max_results)
    except (PlaywrightTimeoutError, Exception) as first_exc:
        print(f"  Browser/page stall detected ({first_exc}). Refreshing YouTube Music and retrying track...")
        refresh_ytmusic_page(page, reason="automatic recovery")
        return add_single_song_to_ytmusic(page, query, max_results=max_results)


def run_migration() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    remaining = prepare_progress_file(SOURCE_FILE, PROGRESS_FILE)
    if not remaining:
        print("No tracks left to process.")
        return

    ensure_chrome_running(YTMUSIC_URL)

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(CDP_URL)
        context = browser.contexts[0] if browser.contexts else browser.new_context()

        yt_page = None
        for tab in context.pages:
            if "music.youtube.com" in tab.url:
                yt_page = tab
                break

        if yt_page is None:
            yt_page = context.pages[0] if context.pages else context.new_page()

        yt_page.bring_to_front()
        if "music.youtube.com" not in (yt_page.url or ""):
            print(f"Opening {YTMUSIC_URL} in Chrome...")
            try:
                yt_page.goto(YTMUSIC_URL, wait_until="domcontentloaded", timeout=30000)
            except Exception as exc:
                print(f"Note: initial navigation to {YTMUSIC_URL} timed out or paused ({exc}); continuing.")
            yt_page.bring_to_front()

        print("\n1. A YouTube Music tab is open in Chrome.")
        print("2. Sign into your YouTube Music account in that tab if you aren't already.")
        input("3. Press ENTER here in the terminal when you're ready to start adding songs...\n")

        for tab in context.pages:
            if "music.youtube.com" in tab.url:
                yt_page = tab
                break
        yt_page.bring_to_front()

        while remaining:
            current_item = remaining[0]
            total_left = len(remaining)
            query = resolve_track_query(current_item)
            print(f"[{total_left} left] Processing: {query}")

            try:
                ok, status = process_song_with_page_recovery(yt_page, query, max_results=3)
                if ok:
                    remaining.pop(0)
                    write_lines_atomically(PROGRESS_FILE, remaining)
                    print(f"  Result: {status} ({len(remaining)} remaining in progress file).")
                else:
                    append_failed_track(FAILED_FILE, f"{current_item} | {query} | {status}")
                    remaining.pop(0)
                    write_lines_atomically(PROGRESS_FILE, remaining)
                    print(f"  Skipped ({status}); logged to {FAILED_FILE}.")
            except Exception as exc:
                write_lines_atomically(PROGRESS_FILE, remaining)
                print(f"  Error on '{query}' even after page refresh: {exc}")
                print("  Progress saved. Stopping safely so you can fix/retry without losing your place.")
                break

        if not remaining:
            print("\nAll songs from the working list have been processed!")
            if PROGRESS_FILE.exists():
                PROGRESS_FILE.unlink()
                print(f"Removed completed progress file: {PROGRESS_FILE}")


if __name__ == "__main__":
    run_migration()
