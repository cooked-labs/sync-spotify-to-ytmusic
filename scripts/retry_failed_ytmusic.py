import os
from pathlib import Path
import time

from playwright.sync_api import sync_playwright

from add_to_ytmusic import (
    DEBUG_PORT,
    FAILED_FILE,
    LOG_DIR,
    YTMUSIC_URL,
    ensure_chrome_running,
    process_song_with_page_recovery,
    resolve_track_query,
    write_lines_atomically,
)

RETRY_PROGRESS_FILE = Path(
    os.environ.get("YTMUSIC_RETRY_PROGRESS_FILE", LOG_DIR / "ytmusic_retry_progress.txt")
)
MANUAL_FAILED_FILE = Path(
    os.environ.get("YTMUSIC_MANUAL_FAILED_FILE", LOG_DIR / "ytmusic_manual.txt")
)

RETRY_PASSES = 3
RETRY_TOP_RESULTS = 10


def ensure_manual_file_exists(manual_path: Path) -> None:
    """Ensure a blank manual review file exists on disk."""
    manual_path.parent.mkdir(parents=True, exist_ok=True)
    if not manual_path.exists():
        manual_path.write_text("", encoding="utf-8")


def parse_failed_line(line: str) -> tuple[str, str, str]:
    """Parse '<spotify_url> | <query> | <reason>' into (url, query, reason)."""
    parts = [part.strip() for part in line.split("|")]
    track_url = parts[0] if len(parts) >= 1 else line.strip()
    saved_query = parts[1] if len(parts) >= 2 else ""
    reason = " | ".join(parts[2:]) if len(parts) >= 3 else ""
    return track_url, saved_query, reason


def load_failed_entries(failed_path: Path) -> list[str]:
    if not failed_path.exists():
        return []
    return [
        line.strip()
        for line in failed_path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]


def is_no_search_match_reason(reason: str) -> bool:
    lower = reason.lower()
    return (
        "no song/artist match" in lower
        or "no song rows found" in lower
    )


def format_manual_entry(track_url: str, query: str) -> str:
    clean_query = query.strip()
    if clean_query and not clean_query.startswith(("http://", "https://")):
        return f"{clean_query} ({track_url})"
    return track_url


def append_unique_manual_entries(manual_path: Path, new_entries: list[str]) -> list[str]:
    """Append entries to ytmusic_manual.txt without duplicating existing lines; return full list."""
    ensure_manual_file_exists(manual_path)
    existing = [
        line.strip()
        for line in manual_path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    seen = set(existing)
    for entry in new_entries:
        if entry not in seen:
            existing.append(entry)
            seen.add(entry)
    write_lines_atomically(manual_path, existing)
    return existing


def run_retry_passes() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    ensure_manual_file_exists(MANUAL_FAILED_FILE)

    initial_entries = load_failed_entries(FAILED_FILE)
    if not initial_entries:
        print(f"No failed tracks found in {FAILED_FILE}. Nothing to retry.")
        return

    ensure_chrome_running(YTMUSIC_URL)

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{DEBUG_PORT}")
        context = browser.contexts[0]

        yt_page = None
        for tab in context.pages:
            if "music.youtube.com" in tab.url:
                yt_page = tab
                break

        if yt_page is None:
            yt_page = context.new_page()
            yt_page.goto(YTMUSIC_URL, wait_until="domcontentloaded")

        yt_page.bring_to_front()

        print("\n1. A YouTube Music tab is open in Chrome.")
        print("2. Make sure you are signed into YouTube Music.")
        input("3. Press ENTER here in the terminal to start retrying failed tracks (3 passes, top 10 results)...\n")

        yt_page.bring_to_front()

        for pass_num in range(1, RETRY_PASSES + 1):
            entries = load_failed_entries(FAILED_FILE)
            if not entries:
                print(f"\nAll failed tracks succeeded before pass {pass_num}!")
                break

            print(f"\n===============================")
            print(f" Retry Pass {pass_num} of {RETRY_PASSES} ({len(entries)} tracks)")
            print(f"===============================")

            # Snapshot the queue into ytmusic_retry_progress.txt for safe tracking during this pass
            write_lines_atomically(RETRY_PROGRESS_FILE, entries)

            # Working copy of FAILED_FILE lines that we update in-place as items succeed or re-fail
            current_failed_lines = list(entries)

            for idx, original_line in enumerate(entries):
                track_url, saved_query, _ = parse_failed_line(original_line)
                # Re-resolve from Spotify if the saved query looked broken or was a raw URL
                if (
                    not saved_query
                    or saved_query.startswith(("http://", "https://"))
                    or "song and lyrics by" in saved_query.lower()
                ):
                    query = resolve_track_query(track_url)
                else:
                    query = saved_query

                remaining_in_pass = len(entries) - idx
                print(f"[Pass {pass_num}/{RETRY_PASSES} | {remaining_in_pass} left] Retrying: {query}")

                try:
                    ok, status = process_song_with_page_recovery(
                        yt_page, query, max_results=RETRY_TOP_RESULTS
                    )
                except Exception as exc:
                    # Replace the entry in FAILED_FILE with the newest error and keep progress safe
                    updated_line = f"{track_url} | {query} | retry pass {pass_num} error: {exc}"
                    if original_line in current_failed_lines:
                        pos = current_failed_lines.index(original_line)
                        current_failed_lines[pos] = updated_line
                    write_lines_atomically(FAILED_FILE, current_failed_lines)
                    write_lines_atomically(RETRY_PROGRESS_FILE, entries[idx:])
                    print(f"  Error on '{query}' even after page refresh: {exc}")
                    print("  Updated error log and saved retry progress. Stopping safely.")
                    return

                if ok:
                    # Remove succeeded entry from FAILED_FILE immediately
                    if original_line in current_failed_lines:
                        current_failed_lines.remove(original_line)
                    write_lines_atomically(FAILED_FILE, current_failed_lines)
                    print(f"  Result: {status} -> removed from {FAILED_FILE.name}.")
                else:
                    # Replace the entry in FAILED_FILE with the newest error
                    updated_line = f"{track_url} | {query} | {status}"
                    if original_line in current_failed_lines:
                        pos = current_failed_lines.index(original_line)
                        current_failed_lines[pos] = updated_line
                    write_lines_atomically(FAILED_FILE, current_failed_lines)
                    print(f"  Still failed ({status}) -> updated entry in {FAILED_FILE.name}.")

                write_lines_atomically(RETRY_PROGRESS_FILE, entries[idx + 1 :])
                time.sleep(0.3)

            if RETRY_PROGRESS_FILE.exists():
                RETRY_PROGRESS_FILE.unlink()

        # After all 3 retry passes, move remaining "no search match" items into ytmusic_manual.txt
        remaining_failed = load_failed_entries(FAILED_FILE)
        manual_candidates = []
        still_in_failed = []

        for line in remaining_failed:
            track_url, query, reason = parse_failed_line(line)
            if is_no_search_match_reason(reason):
                manual_candidates.append(format_manual_entry(track_url, query))
            else:
                still_in_failed.append(line)

        if manual_candidates:
            write_lines_atomically(FAILED_FILE, still_in_failed)

        all_manual = append_unique_manual_entries(MANUAL_FAILED_FILE, manual_candidates)

        print("\n==========================================")
        print(" Retry Summary & Manual Review List")
        print("==========================================")
        print(f"Remaining non-search errors in {FAILED_FILE}: {len(still_in_failed)}")
        print(f"Songs saved to {MANUAL_FAILED_FILE}: {len(all_manual)}")

        if all_manual:
            print("\nCopy and paste any of the songs below into YouTube Music to add them manually:\n")
            for entry in all_manual:
                # Print clean "<Song> - <Artist>" first so it's immediately pasteable into YT Music search
                clean_search = entry.split(" (http", 1)[0].strip()
                print(f"  {clean_search}   -->   {entry}")
        else:
            print("\nNo unfound songs require manual addition!")


if __name__ == "__main__":
    run_retry_passes()
