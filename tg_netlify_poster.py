import json
import os
import re
import time
import urllib.parse
import urllib.request

SOURCE_FEEDS = [
    "https://deshiviralbd827.blogspot.com/feeds/posts/default?alt=json&max-results=15",
    "https://8kvideobd.blogspot.com/feeds/posts/default?alt=json&max-results=15",
]

NETLIFY_BASE_URL = "https://video-link-hub.netlify.app/"
BOT_TOKEN = "8960477528:AAFYRfLQRFiMYoPnTEvnuKhycYUgh7M-uUw"
CHANNEL_ID = "-1003983844084"
MAX_POSTS_PER_RUN = 5
INTERVAL_SECONDS = 900

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(BASE_DIR, "published_keys.json")

BLOCKED_DOMAINS = [
    "blogger.googleusercontent.com",
    "arwf.org",
    "auctionr.org",
    "bicea.org",
    "afders.org",
    "benchform.org",
    "biomanos.org",
    "giriudog.com",
]

PREFERRED_KEYWORDS = [
    "mega.nz",
    "mediafire.com",
    "terabox",
    "t.me",
    ".mp4",
    ".mkv",
    "drive.google.com",
]

DEFAULT_THUMB = "https://via.placeholder.com/1280x720/0d1017/38bdf8?text=HD+Media+Preview"


def load_published_keys():
    if not os.path.exists(STATE_FILE):
        return []
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_published_keys(key_set):
    trimmed = list(key_set)[-400:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(trimmed, f, ensure_ascii=False, indent=2)


def fetch_json(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def extract_high_res_thumb(html):
    match = re.search(r'<img[^>]+src="([^">]+)"', html)
    if not match:
        return DEFAULT_THUMB
    thumb = match.group(1)
    thumb = re.sub(r"/s\d+(-c)?/", "/w1280/", thumb)
    thumb = re.sub(r"/w\d+-h\d+[^/]*/", "/w1280/", thumb)
    return thumb


def extract_destination_url(html, entry):
    candidates = re.findall(r'href="(https?://[^"]+)"', html)
    filtered = [
        u for u in candidates
        if not any(bad in u for bad in BLOCKED_DOMAINS)
    ]

    for url in filtered:
        if any(key in url.lower() for key in PREFERRED_KEYWORDS):
            return url

    if filtered:
        return filtered[0]

    for link_obj in entry.get("link", []):
        if link_obj.get("rel") == "alternate" and link_obj.get("href"):
            return link_obj["href"]

    return "https://deshiviralbd827.blogspot.com/"


def build_netlify_unlock_url(title, thumb, dest_url):
    base = NETLIFY_BASE_URL if NETLIFY_BASE_URL.endswith("/") else NETLIFY_BASE_URL + "/"
    query = urllib.parse.urlencode({
        "title": title,
        "thumb": thumb,
        "link": dest_url,
    })
    return f"{base}?{query}"


def send_telegram_link(title, unlock_url):
    text = f"🎬 <b>{title}</b>\n\n👉 <a href=\"{unlock_url}\">Watch / Download Here</a>\n\n{unlock_url}"
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    payload = json.dumps({
        "chat_id": CHANNEL_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }).encode("utf-8")

    req = urllib.request.Request(
        api_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8")
            print(f"TG status: {resp.status} | {body}", flush=True)
            return resp.status == 200
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        print(f"TG HTTP error: {e.code} | {err_body}", flush=True)
        return False
    except Exception as e:
        print(f"TG request error: {e}", flush=True)
        return False


def run_once():
    published_keys = load_published_keys()
    key_set = set(published_keys)
    all_entries = []

    for idx, feed_url in enumerate(SOURCE_FEEDS, start=1):
        try:
            status, data = fetch_json(feed_url)
            entries = data.get("feed", {}).get("entry", [])
            print(f"Feed #{idx} status: {status} | entries found: {len(entries)}", flush=True)
            if status == 200:
                all_entries.extend(entries)
        except Exception as e:
            print(f"Feed #{idx} error: {e}", flush=True)

    if not all_entries:
        print("No entries found from active feeds.", flush=True)
        return

    ordered = list(reversed(all_entries))
    sent_count = 0

    for entry in ordered:
        if sent_count >= MAX_POSTS_PER_RUN:
            print(f"Reached safe batch limit ({MAX_POSTS_PER_RUN}). Remaining will run next time.", flush=True)
            break

        raw_title = entry.get("title", {}).get("$t", "New Video Post")
        clean_title = re.sub(r"\s+", " ", raw_title).strip()
        pub_time = entry.get("published", {}).get("$t", "")
        post_key = f"{clean_title}__{pub_time}"

        if post_key in key_set:
            print(f"Skipped duplicate: {clean_title}", flush=True)
            continue

        raw_html = entry.get("content", {}).get("$t", "")
        thumb_url = extract_high_res_thumb(raw_html)
        dest_url = extract_destination_url(raw_html, entry)
        unlock_url = build_netlify_unlock_url(clean_title, thumb_url, dest_url)

        ok = send_telegram_link(clean_title, unlock_url)
        if ok:
            key_set.add(post_key)
            sent_count += 1
        else:
            break

        time.sleep(1)

    save_published_keys(key_set)
    print(f"Run finished. Sent: {sent_count} | Sleeping {INTERVAL_SECONDS}s...", flush=True)


def main():
    while True:
        try:
            run_once()
        except Exception as e:
            print(f"Loop error: {e}", flush=True)
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()