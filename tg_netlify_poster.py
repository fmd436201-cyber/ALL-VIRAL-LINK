import json
import os
import random
import re
import time
import urllib.request

BOT_TOKEN = "8960477528:AAFYRfLQRFiMYoPnTEvnuKhycYUgh7M-uUw"
CHANNEL_ID = "-1003983844084"
NETLIFY_BASE_URL = "https://video-link-hub.netlify.app/"

ADMIN_DB_BASE = "https://video-link-hub-default-rtdb.asia-southeast1.firebasedatabase.app"
DEFAULT_BLOGS = [
    "https://deshiviralbd827.blogspot.com",
    "https://8kvideobd.blogspot.com",
]
DEFAULT_VIDORA_URL = "https://viral-video-b3e0d-default-rtdb.firebaseio.com/movies.json"

STATE_FILE = "posted_ids.json"

# প্রতি পোস্টের পর র‍্যান্ডম বিরতির অপশন (মিনিটে: ৩, ৪, ৭, ৯ মিনিট)
RANDOM_DELAY_MINUTES = [3, 4, 7, 9]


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
            json.dump(list(posted_set)[-5000:], f)
    except Exception:
        pass


def fetch_admin_settings():
    """Admin Panel থেকে সোর্স সেটিংস চেক করবে"""
    try:
        url = f"{ADMIN_DB_BASE}/hub_settings.json?_={int(time.time())}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def fetch_manual_videos():
    """Admin Panel থেকে যোগ করা ম্যানুয়াল ভিডিও (b=0) সংগ্রহ করবে"""
    try:
        url = f"{ADMIN_DB_BASE}/manual_videos.json?_={int(time.time())}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8")) or {}
        items = []
        if isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, dict):
                    items.append((v.get("ts") or 0, k))
        items.sort(key=lambda x: (x[0], x[1]))
        return [k for _, k in items]
    except Exception as e:
        print(f"Manual videos fetch error: {e}", flush=True)
        return []


def fetch_all_blogger_entries(idx, base_url):
    """ব্লগার সোর্স থেকে পুরনো থেকে নতুন সব পোস্ট পেজিনেশন করে সংগ্রহ করবে"""
    all_entries = []
    start_index = 1
    page_size = 150
    status = 0

    while True:
        ts = int(time.time())
        feed_url = (
            f"{base_url.rstrip('/')}/feeds/posts/default"
            f"?alt=json&orderby=published&start-index={start_index}&max-results={page_size}&_={ts}"
        )
        req = urllib.request.Request(
            feed_url,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            },
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            status = resp.getcode()
            data = json.loads(resp.read().decode("utf-8"))

        feed = data.get("feed", {})
        entries = feed.get("entry", [])
        total_results = int(feed.get("openSearch$totalResults", {}).get("$t", 0))

        if not entries:
            break

        all_entries.extend(entries)
        start_index += len(entries)

        if len(entries) < page_size or (total_results > 0 and start_index > total_results):
            break

    print(f"Feed #{idx} status: {status} | total entries loaded: {len(all_entries)}", flush=True)
    return all_entries


def fetch_all_vidora_free(vidora_url):
    """৩য় সোর্স (VIDORA Firebase) থেকে সব পুরনো ও নতুন Free ভিডিও সংগ্রহ করবে"""
    ts = int(time.time())
    url = f"{vidora_url}?_={ts}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        status = resp.getcode()
        data = json.loads(resp.read().decode("utf-8")) or {}

    free_items = []
    if isinstance(data, dict):
        for k, m in data.items():
            if not isinstance(m, dict):
                continue
            if m.get("status") == "premium":
                continue
            created = m.get("createdAt") or 0
            free_items.append((created, k))

    free_items.sort(key=lambda x: (x[0], x[1]))
    ids = [k for _, k in free_items]
    print(f"Feed #3 (VIDORA Free) status: {status} | total entries loaded: {len(ids)}", flush=True)
    return ids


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
    with urllib.request.urlopen(req, timeout=25) as resp:
        status = resp.getcode()
        body = resp.read().decode("utf-8")
    print(f"TG status: {status} | {body}", flush=True)


def collect_pending_queue(posted):
    """সব সোর্স মিলিয়ে যেসব ভিডিও এখনো চ্যানেলে পোস্ট হয়নি সেগুলোর কিউ তৈরি করবে"""
    pending_urls = []
    settings = fetch_admin_settings()

    # ০. Admin Panel থেকে যোগ করা ম্যানুয়াল ভিডিও (b=0)
    for post_id in fetch_manual_videos():
        unique_key = f"0_{post_id}"
        if unique_key not in posted:
            short_url = f"{NETLIFY_BASE_URL.rstrip('/')}/?b=0&p={post_id}"
            pending_urls.append((unique_key, short_url))

    # ১ ও ২. ব্লগার সোর্স (Admin Panel থেকে অন থাকলে)
    sources = [
        (1, settings.get("src1Enabled", True), settings.get("src1Url") or DEFAULT_BLOGS[0]),
        (2, settings.get("src2Enabled", True), settings.get("src2Url") or DEFAULT_BLOGS[1]),
    ]

    for idx, enabled, base_url in sources:
        if not enabled or not base_url:
            continue
        try:
            entries = fetch_all_blogger_entries(idx, base_url)
            for entry in reversed(entries):
                post_id = extract_post_id(entry)
                if not post_id:
                    continue
                unique_key = f"{idx}_{post_id}"
                if unique_key not in posted:
                    short_url = f"{NETLIFY_BASE_URL.rstrip('/')}/?b={idx}&p={post_id}"
                    pending_urls.append((unique_key, short_url))
        except Exception as e:
            print(f"Feed #{idx} error: {e}", flush=True)

    # ৩. VIDORA Free ভিডিও সোর্স (Admin Panel থেকে অন থাকলে)
    if settings.get("src3Enabled", True):
        vidora_url = settings.get("src3Url") or DEFAULT_VIDORA_URL
        try:
            vidora_ids = fetch_all_vidora_free(vidora_url)
            for post_id in vidora_ids:
                unique_key = f"3_{post_id}"
                if unique_key not in posted:
                    short_url = f"{NETLIFY_BASE_URL.rstrip('/')}/?b=3&p={post_id}"
                    pending_urls.append((unique_key, short_url))
        except Exception as e:
            print(f"Feed #3 error: {e}", flush=True)

    return pending_urls


def run_worker():
    while True:
        posted = load_posted()
        pending_queue = collect_pending_queue(posted)
        print(f"Pending videos in queue: {len(pending_queue)}", flush=True)

        if not pending_queue:
            print("No new posts right now. Checking again in 120s...", flush=True)
            time.sleep(120)
            continue

        for unique_key, short_url in pending_queue:
            try:
                send_telegram_post(short_url)
                posted.add(unique_key)
                save_posted(posted)

                wait_mins = random.choice(RANDOM_DELAY_MINUTES)
                wait_seconds = (wait_mins * 60) + random.randint(0, 30)
                print(
                    f"Posted: {short_url} | Next post in ~{wait_mins} min ({wait_seconds}s)...",
                    flush=True,
                )
                time.sleep(wait_seconds)
            except Exception as e:
                print(f"TG send error ({short_url}): {e}", flush=True)
                time.sleep(30)


if __name__ == "__main__":
    run_worker()
