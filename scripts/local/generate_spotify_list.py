import os
import time
from playwright.sync_api import sync_playwright


def _find_or_open_tab(context, url_prefix: str, default_url: str):
    for page in context.pages:
        try:
            if url_prefix in (page.url or ""):
                page.bring_to_front()
                return page
        except Exception:
            pass
    page = context.new_page()
    page.goto(default_url, wait_until="domcontentloaded")
    page.bring_to_front()
    return page


def _collect_tracks_with_scroll(page):
    seen = {}
    stagnant_rounds = 0
    last_reported = 0

    def harvest():
        items = page.evaluate("""() => {
            const anchors = Array.from(document.querySelectorAll('a[href*="/track/"]'));
            const out = [];
            for (const a of anchors) {
                const href = (a.href || '').split('?')[0];
                if (!href || !href.includes('/track/')) continue;
                const title = (a.innerText || '').trim();
                const row = a.closest('[data-testid="tracklist-row"]') || a.closest('[role="row"]') || a.parentElement;
                let artist = '';
                if (row) {
                    const artists = Array.from(row.querySelectorAll('a[href*="/artist/"]'))
                        .map(el => (el.innerText || '').trim())
                        .filter(Boolean);
                    artist = artists.join(', ');
                }
                out.push({ href, title, artist });
            }
            return out;
        }""")
        added = 0
        for it in items:
            href = it["href"]
            if href not in seen:
                seen[href] = it
                added += 1
            else:
                if not seen[href].get("title") and it.get("title"):
                    seen[href]["title"] = it["title"]
                if not seen[href].get("artist") and it.get("artist"):
                    seen[href]["artist"] = it["artist"]
        return added

    harvest()
    print(f"Found {len(seen)} unique tracks so far...", flush=True)
    last_reported = len(seen)

    max_rounds = int(os.environ.get("SPOTIFY_SCROLL_MAX_ROUNDS", "400"))
    stagnant_limit = int(os.environ.get("SPOTIFY_SCROLL_STAGNANT_ROUNDS", "12"))

    for round_idx in range(1, max_rounds + 1):
        prev_count = len(seen)
        scroll_info = page.evaluate("""() => {
            const candidates = [
                document.querySelector('[data-testid="playlist-tracklist"]')?.parentElement,
                document.querySelector('.main-view-container__scroll-node'),
                document.querySelector('[data-overlayscrollbars-viewport]'),
                document.scrollingElement,
                document.documentElement,
            ].filter(Boolean);

            const scrollable = candidates.filter(c => c.scrollHeight > c.clientHeight + 50);
            scrollable.sort((a, b) => (b.scrollHeight - b.clientHeight) - (a.scrollHeight - a.clientHeight));
            const el = scrollable[0] || document.scrollingElement || document.documentElement;

            const before = el.scrollTop;
            const step = Math.max(350, Math.floor(el.clientHeight * 0.75));
            const next = Math.min(el.scrollHeight, before + step);
            el.scrollTop = next;
            if (window.scrollTo) {
                window.scrollTo(0, next);
            }
            const rows = document.querySelectorAll('[data-testid="tracklist-row"], [role="row"]');
            if (rows.length) {
                rows[rows.length - 1].scrollIntoView({ block: 'end' });
            }
            return {
                before,
                after: el.scrollTop,
                scrollHeight: el.scrollHeight,
                clientHeight: el.clientHeight,
            };
        }""")

        # Wait longer if Spotify is still fetching virtualized rows
        time.sleep(0.9 if stagnant_rounds >= 3 else 0.45)
        harvest()

        count = len(seen)
        if count != last_reported:
            print(f"Found {count} unique tracks so far...", flush=True)
            last_reported = count

        at_bottom = (
            scroll_info["after"] + scroll_info["clientHeight"] >= scroll_info["scrollHeight"] - 8
            and scroll_info["after"] >= scroll_info["before"]
        )
        if count == prev_count and at_bottom:
            stagnant_rounds += 1
            if stagnant_rounds >= stagnant_limit:
                break
        elif count == prev_count and scroll_info["after"] == scroll_info["before"]:
            stagnant_rounds += 1
            if stagnant_rounds >= stagnant_limit:
                break
        else:
            stagnant_rounds = 0

    # Scroll back to top so the view is left clean
    page.evaluate("""() => {
        const el = document.querySelector('.main-view-container__scroll-node') || document.scrollingElement;
        if (el) el.scrollTop = 0;
        if (window.scrollTo) window.scrollTo(0, 0);
    }""")

    tracks = list(seen.values())
    print(f"Finished scrolling: {len(tracks)} total unique tracks collected.", flush=True)
    return tracks


def scrape_any_playlist():
    cdp_url = os.environ.get("CDP_URL", "http://127.0.0.1:9222")
    print(f"Reusing existing Chrome debug session at {cdp_url}.")
    print("Opening https://open.spotify.com in a Chrome tab...")
    print()
    print("1. Log into Spotify in the Chrome window (if not already logged in).")
    print("2. Navigate to Liked Songs or ANY playlist and wait for the tracks to appear.")

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        page = _find_or_open_tab(context, "open.spotify.com", "https://open.spotify.com")

        input("3. Press ENTER here in the terminal once the songs are visible...")

        tracks = _collect_tracks_with_scroll(page)
        return tracks


if __name__ == "__main__":
    tracks = scrape_any_playlist()
    links_path = os.environ.get("SPOTIFY_LINKS_FILE", "/app/log/spotify_links.txt")
    tracks_path = os.environ.get("SPOTIFY_TRACKS_FILE", "/app/log/spotify_tracks.txt")
    os.makedirs(os.path.dirname(links_path), exist_ok=True)
    os.makedirs(os.path.dirname(tracks_path), exist_ok=True)

    with open(links_path, "w", encoding="utf-8") as f:
        for t in tracks:
            f.write(t["href"] + "\n")

    with open(tracks_path, "w", encoding="utf-8") as f:
        for t in tracks:
            title = t.get("title") or t["href"]
            artist = t.get("artist") or ""
            line = f"{title} - {artist}" if artist else title
            f.write(line + "\n")

    print(f"Saved {len(tracks)} track links to {links_path}")
    print(f"Saved {len(tracks)} tracks to {tracks_path}")
