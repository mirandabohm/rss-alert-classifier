#!/usr/bin/env python
import os, csv, time, json, argparse, webbrowser, textwrap
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Tuple
import re, requests, feedparser
from html.parser import HTMLParser
from dateutil import parser as dtparser
from dotenv import load_dotenv
from win10toast_click import ToastNotifier

# --- Setup ---
ROOT = Path(__file__).resolve().parent
LOGS_DIR = ROOT / "logs"
REPORTS_DIR = ROOT / "reports"
STATE_DIR = ROOT / "state"
for d in [LOGS_DIR, REPORTS_DIR, STATE_DIR]:
    d.mkdir(parents=True, exist_ok=True)
toaster = ToastNotifier()

load_dotenv(ROOT / ".env")
HF_TOKEN = os.getenv("HF_TOKEN", "")
HF_ENDPOINT = os.getenv("HF_ENDPOINT", "")
CONF_THRESHOLD = float(os.getenv("CONF_THRESHOLD", "0.6"))
RSS_FEEDS = [l.strip() for l in (ROOT / "feeds.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]
ALERT_LOG_CSV = LOGS_DIR / "alert_summary.csv"
SEEN_FILE = STATE_DIR / "seen.json"

CATEGORIES = ["Treasury", "Muni", "Corporate", "Economic Data", "News", "Commentary", "Other"]
CSV_HEADER = [
    "TimestampUTC",       # When it was processed
    "Source",             # RSS feed source URL
    "Title",              # Title of the entry
    "Summary",            # Cleaned summary of the entry
    "Link",               # URL to the entry
    "Category",           # ML label (e.g., Treasury, Muni, etc.)
    "ClassificationMode",# 'ML' or 'Rules' fallback
    "ModelLabel",         # Raw label from ML model
    "ModelConfidencePct",# Confidence %
    "MLLatencyMs",        # Inference time
    "MatchedKeyword",     # (Optional) if fallback used
    "Severity",           # Fixed 'Info' or other (if you want to expand)
    "WasPosted",          # Bool: Was it processed/logged
    "Channel",            # Same as Category or could be removed
    "RunId"               # Optional: unique run/tracking ID
]

# --- Utilities ---
class HTMLStripper(HTMLParser):
    def __init__(self): super().__init__(); self.fed = []
    def handle_data(self, d): self.fed.append(d)
    def get_data(self): return ''.join(self.fed)

def strip_html(html: str) -> str:
    html = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    stripper = HTMLStripper(); stripper.feed(html)
    return stripper.get_data()

def truncate_with_ellipsis(text: str, max_len: int) -> str:
    """
    Truncate text to a max length and append ellipsis (...) if it overflows.
    """
    text = text.strip().replace('\n', ' ').replace('\r', '')
    if len(text) <= max_len:
        return text
    return text[:max_len - 3].rstrip() + '...'

def load_seen() -> Dict[str, bool]:
    return json.loads(SEEN_FILE.read_text()) if SEEN_FILE.exists() else {}

def save_seen(seen: Dict[str, bool]) -> None:
    SEEN_FILE.write_text(json.dumps(seen, indent=2))

def classify_text(text: str, retries: int = 3, delay: float = 2.0) -> Tuple[str, float, int]:
    t0 = time.perf_counter()
    headers = {
        "Authorization": f"Bearer {HF_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "inputs": text,
        "parameters": {
            "candidate_labels": CATEGORIES,
            "multi_label": False,
            "hypothesis_template": "This headline relates to {}."
        }
    }

    for attempt in range(retries):
        try:
            response = requests.post(HF_ENDPOINT, headers=headers, json=payload, timeout=10)
            latency = int((time.perf_counter() - t0) * 1000)
            response.raise_for_status()
            j = response.json()
            return j["labels"][0], j["scores"][0], latency
        except Exception as e:
            print(f"[Retry {attempt+1}/{retries}] Classification failed: {e}")
            time.sleep(delay)

    return "Other", 0.0, int((time.perf_counter() - t0) * 1000)

def ensure_csv(file_path: Path):
    if not file_path.exists():
        with open(file_path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(CSV_HEADER)

def log_entry(row: List, category: str):
    category_file = LOGS_DIR / f"{category.lower().replace(' ', '_')}.csv"
    ensure_csv(category_file)
    with open(category_file, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(row)

    ensure_csv(ALERT_LOG_CSV)
    with open(ALERT_LOG_CSV, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(row)

def generate_entry_id(entry) -> str:
    return entry.get("id") or entry.get("link") or entry.get("title")

def show_toast(title: str, message: str, url: str = None, duration: int = 6):
    try:
        toaster.show_toast(
            title=title,
            msg=message[:250],
            duration=duration,
            icon_path=None,
            threaded=True,
            callback_on_click=lambda: webbrowser.open(url) if url else None
        )
        while toaster.notification_active():
            time.sleep(0.1)  # Prevent overlapping toasts
    except Exception as e:
        print(f"Toast failed: {e}")

# --- Core Logic ---
def process_entry(feed_url: str, entry) -> None:
    title = entry.get("title", "").strip()
    raw_summary = entry.get("summary", "") or entry.get("description", "")
    summary = strip_html(raw_summary)
    link = entry.get("link", "")
    timestamp = datetime.now(timezone.utc).isoformat()
    eid = generate_entry_id(entry)

    full_text = f"{title}\n{summary}"
    label, conf, latency = classify_text(full_text)
    category = label if conf >= CONF_THRESHOLD else "Other"

    row = [
        timestamp, feed_url, title, summary, link,
        category, "ML", label, round(conf*100, 2), latency,
        "", "Info", True, category, ""
    ]

    log_entry(row, category)

    # Show Windows toast notification
    MAX_TITLE_LEN = 60
    safe_title = truncate_with_ellipsis(title, MAX_TITLE_LEN)

    toast_title = f"🔔 {category} Alert: {safe_title}"
    safe_summary = truncate_with_ellipsis(summary.strip(), 160)
    toast_msg = f"{safe_summary} | Confidence: {round(conf * 100, 1)}%"

    show_toast(toast_title, toast_msg, url=link)


    print(f"Logged to {category}: {title[:60]}")

def monitor_feeds():
    seen = load_seen()
    updated = False

    for feed_url in RSS_FEEDS:
        try:
            parsed = feedparser.parse(feed_url)
            for entry in parsed.entries:
                eid = generate_entry_id(entry)
                if eid in seen:
                    continue  # Already logged
                seen[eid] = True  # Mark as seen before processing
                updated = True
                process_entry(feed_url, entry)
                time.sleep(0.5)
        except Exception as e:
            print(f"Error processing feed: {feed_url}: {e}")

    if updated:
        save_seen(seen)

def generate_summary_report():
    today = datetime.now(timezone.utc).date().isoformat()
    md_path = REPORTS_DIR / f"summary_{today}.md"
    with open(md_path, "w", encoding="utf-8") as out:
        out.write(f"# 📊 Alert Summary for {today}\n\n")
        for category in CATEGORIES:
            file = LOGS_DIR / f"{category.lower().replace(' ', '_')}.csv"
            if not file.exists():
                continue
            with open(file, newline="", encoding="utf-8") as f:
                rows = [r for r in csv.DictReader(f) if r["TimestampUTC"].startswith(today)]
            if not rows:
                continue
            out.write(f"## {category} ({len(rows)} items)\n\n")
            for r in rows:
                out.write(f"### {r['Title']}\n")
                out.write(f"{r['Summary']}\n\n[Link]({r['Link']})\n\n---\n\n")
    print(f"📄 Summary written to {md_path}")

# --- CLI ---
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--generate-summary", action="store_true", help="Generate markdown summary report")
    ap.add_argument("--monitor", action="store_true", help="Run RSS feed monitor")
    args = ap.parse_args()

    if args.generate_summary:
        generate_summary_report()
    elif args.monitor:
        monitor_feeds()
    else:
        ap.print_help()

if __name__ == "__main__":
    main()
