import json
import os
import re
import time
import urllib.request

BOT_TOKEN = "8960477528:AAFYRfLQRFiMYoPnTEvnuKhycYUgh7M-uUw"
CHANNEL_ID = "-1003983844084"
NETLIFY_BASE_URL = "https://video-link-hub.netlify.app/"

BLOGS = [
    "https://deshiviralbd827.blogspot.com",
    "https://8kvideobd.blogspot.com",
]

STATE_FILE = "posted_ids.json"
MAX_PER_RUN = 15
SLEEP_SECONDS = 30


def load_posted():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()


def save_posted(posted_set):
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(list(posted_set)[-1000:], f)
    except Exception:
        pass


def fetch_feed(idx, base_url):
    ts = int(time.time())
    feed_url = f"{base_url.rstrip('/')}/feeds/posts/default?alt=json&orderby=published&max-results=50&_={ts}"
    req = urllib.request.Request(
        feed_url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        status = resp.getcode()
        data = json.loads(resp.read().decode("utf-8"))
    entries = data.get("feed", {}).get("entry", [])
    print(f"Feed #{idx} status: {status} | entries found: {len(entries)}", flush=True)
    return entries


def extract_post_id(entry):
    raw_id = entry.get("id", {}).get("$t", "")
    m = re.search(r"post-(\d+)", raw_id)
    return m.group(1) if m else ""


def send_telegram_post(short_url):
    payload = {
        "chat_id": CHANNEL_ID,
        "text": short_url,
        "link_preview_options": {
            "url": short_url,
            "is_disabled": False,
            "prefer_large_media": True,
            "show_above_text": False,
        },
    }
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        api_url,
        data=data,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        status = resp.getcode()
        body = resp.read().decode("utf-8")
    print(f"TG status: {status} | {body}", flush=True)


def run_once():
    posted = load_posted()
    sent_count = 0

    for idx, base_url in enumerate(BLOGS, start=1):
        try:
            entries = fetch_feed(idx, base_url)
        except Exception as e:
            print(f"Feed #{idx} error: {e}", flush=True)
            continue

        for entry in reversed(entries):
            if sent_count >= MAX_PER_RUN:
                break
            post_id = extract_post_id(entry)
            if not post_id:
                continue
            unique_key = f"{idx}_{post_id}"
            if unique_key in posted:
                continue

            short_url = f"{NETLIFY_BASE_URL.rstrip('/')}/?b={idx}&p={post_id}"

            try:
                send_telegram_post(short_url)
                posted.add(unique_key)
                save_posted(posted)
                sent_count += 1
                time.sleep(2)
            except Exception as e:
                print(f"TG send error: {e}", flush=True)

        if sent_count >= MAX_PER_RUN:
            print(f"Reached safe batch limit ({MAX_PER_RUN}). Remaining will run in 30s.", flush=True)
            break

    print(f"Run finished. Sent: {sent_count} | Sleeping {SLEEP_SECONDS}s...", flush=True)


if __name__ == "__main__":
    while True:
        run_once()
        time.sleep(SLEEP_SECONDS)
