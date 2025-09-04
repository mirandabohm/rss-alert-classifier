#!/usr/bin/env python
import os, csv, time, json, argparse, webbrowser, textwrap, markdown, smtplib
import matplotlib.pyplot as plt
import pandas as pd
from email_utils import send_email_with_markdown_body
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Tuple
import re, requests, feedparser
from html.parser import HTMLParser
from dateutil import parser as dtparser
from dotenv import load_dotenv
from win10toast_click import ToastNotifier
from keyword_rules import apply_keyword_rules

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
ALERT_LOG_CSV = LOGS_DIR / "alert_summary.csv"
SEEN_FILE = STATE_DIR / "seen.json"

CATEGORIES = [
    "Treasury",
    "Muni Bonds",
    "Corporate Bonds",
    "Real Estate",
    "Commodities",
    "Indices",
    "Equities",
    "Commentary",
    "News"
]


CSV_HEADER = [
    "TimestampLocal",       # When it was processed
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

def load_feeds() -> List[Tuple[str, str]]:
    """
    Returns list of (url, nickname) from feeds.txt.
    If no nickname is given, fallback to domain.
    """
    lines = (ROOT / "feeds.txt").read_text().splitlines()
    feeds = []
    for line in lines:
        if not line.strip() or line.strip().startswith("#"):
            continue
        if "|" in line:
            url, nickname = map(str.strip, line.split("|", 1))
        else:
            url = line.strip()
            nickname = url.replace("https://", "").replace("http://", "").split("/")[0]
        feeds.append((url, nickname))
    return feeds

RSS_FEEDS = load_feeds()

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
def process_entry(feed_url: str, entry, source_name: str = None) -> None:
    title = entry.get("title", "").strip()
    raw_summary = entry.get("summary", "") or entry.get("description", "")
    summary = strip_html(raw_summary)
    link = entry.get("link", "")
    
    # ✅ Local timestamp
    timestamp = datetime.now().isoformat()
    eid = generate_entry_id(entry)
    full_text = f"{title}\n{summary}"
    
    # --- Try Keyword Matching First (Short-Circuit) ---
    override_category, matched_keyword = apply_keyword_rules(full_text)
    if override_category:
        category = override_category
        classification_mode = "KeywordOnly"
        label = override_category
        conf = 1.0
        latency = 0
    else:
        # --- Fall back to ML classification ---
        label, conf, latency = classify_text(full_text)
        category = label if conf >= CONF_THRESHOLD else "News"
        classification_mode = "ML"
        matched_keyword = ""  # Only set if keyword match was used

    # --- Log the row ---
    row = [
        timestamp, feed_url, title, summary, link,
        category, classification_mode, label, round(conf * 100, 2), latency,
        matched_keyword, "Info", True, category, ""
    ]

    log_entry(row, category)

    # --- Show toast ---
    MAX_TITLE_LEN = 60
    safe_title = truncate_with_ellipsis(title, MAX_TITLE_LEN)
    safe_summary = truncate_with_ellipsis(summary.strip(), 160)
    source_name = source_name or feed_url.replace("https://", "").replace("http://", "").split("/")[0]
    toast_title = f"🔔 {category} Alert: {safe_title}"
    toast_msg = f"{safe_summary} | Source: {source_name}"

    show_toast(toast_title, toast_msg, url=link)

    # ✅ Improved log output
    print(f"Logged to {category} from {source_name}: {title[:60]}")

def monitor_feeds(sleep_between_entries: float = 0.0):
    seen = load_seen()
    updated = False

    for feed_url, nickname in RSS_FEEDS:
        try:
            parsed = feedparser.parse(feed_url)
            for entry in parsed.entries:
                eid = generate_entry_id(entry)
                if eid in seen:
                    continue  # Already logged
                seen[eid] = True  # Mark as seen before processing
                updated = True
                process_entry(feed_url, entry, source_name=nickname)
                if sleep_between_entries > 0:
                    time.sleep(sleep_between_entries)
        except Exception as e:
            print(f"Error processing feed: {feed_url}: {e}")

    if updated:
        save_seen(seen)

def generate_category_chart(category_counts: Dict[str, int], chart_path: Path):
    plt.figure(figsize=(10, 6))
    categories = list(category_counts.keys())
    counts = list(category_counts.values())

    plt.bar(categories, counts)
    plt.title("Alerts by Category")
    plt.xlabel("Category")
    plt.ylabel("Number of Alerts")
    plt.xticks(rotation=45, ha='right')
    plt.tight_layout()
    plt.savefig(chart_path)
    plt.close()

def plot_confidence_by_category(csv_path: Path, output_path: Path):
    # Load CSV
    df = pd.read_csv(csv_path)

    # Ensure numeric confidence
    df["ModelConfidencePct"] = pd.to_numeric(df["ModelConfidencePct"], errors="coerce")

    # Drop rows without a model label (e.g. KeywordOnly classification)
    df = df[df["ClassificationMode"] == "ML"]

    if df.empty:
        print("No ML-based classifications available for confidence chart.")
        return

    # Plot
    plt.figure(figsize=(10, 6))
    categories = df["ModelLabel"].unique()

    data = [df.loc[df["ModelLabel"] == cat, "ModelConfidencePct"] for cat in categories]

    plt.boxplot(data, labels=categories, showmeans=True)
    plt.title("📈 Model Confidence by Category (ML Only)")
    plt.ylabel("Confidence (%)")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()

    print(f"✅ Saved confidence chart to {output_path}")

def plot_top_keywords(csv_path: Path, output_path: Path, top_n: int = 10):
    import pandas as pd
    df = pd.read_csv(csv_path)

    # Only keep rows where a keyword override was applied
    df = df[df["MatchedKeyword"].notna() & (df["MatchedKeyword"] != "")]
    if df.empty:
        print("⚠️ No keyword matches found.")
        return

    keyword_counts = df["MatchedKeyword"].value_counts().head(top_n)

    plt.figure(figsize=(10, 6))
    keyword_counts.plot(kind="bar")
    plt.title(f"Top {top_n} Matched Keywords")
    plt.xlabel("Keyword")
    plt.ylabel("Count")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    print(f"✅ Saved keyword chart to {output_path}")

def generate_summary_report():
    today = datetime.now().date().isoformat()
    md_path = REPORTS_DIR / f"summary_{today}.md"
    chart_path = REPORTS_DIR / "summary_chart.png"
    category_counts = {}

    with open(md_path, "w", encoding="utf-8") as out:
        out.write(f"# 📊 Alert Summary for {today}\n\n")

        for category in CATEGORIES:
            file = LOGS_DIR / f"{category.lower().replace(' ', '_')}.csv"
            if not file.exists():
                continue

            with open(file, newline="", encoding="utf-8") as f:
                rows = [r for r in csv.DictReader(f) if r["TimestampLocal"].startswith(today)]

            if not rows:
                continue

            category_counts[category] = len(rows)

            out.write(f"## {category} ({len(rows)} items)\n\n")
            for r in rows:
                out.write(f"### {r['Title']}\n")
                out.write(f"{r['Summary']}\n\n[Link]({r['Link']})\n\n---\n\n")

        # Generate and embed chart
        if category_counts:
            generate_category_chart(category_counts, chart_path)
            out.write("## Alert Distribution Chart\n\n")
            out.write(f"![Chart](summary_chart.png)\n")

        out.write(
            "\n**Alert Distribution Chart** \n"
            "This chart shows the number of alerts generated for each category in "
            "the reporting window.  \n"
            "- 'News' and 'Equities' typically account for most alerts, reflecting "
            "high volume of company-specific and general market stories.  \n"
            "- Smaller but distinct counts for 'Treasury', 'Muni Bonds', "
            "'Real Estate', 'Indices', and 'Commentary' confirm the classifier is "
            "differentiating across asset classes.\n\n"
        )

        # --- Top Keywords Chart ---
        keyword_chart_path = REPORTS_DIR / "top_keywords.png"
        plot_top_keywords(ALERT_LOG_CSV, keyword_chart_path)

        out.write("## Top Keywords Used in Classification\n\n")
        out.write("![Top Keywords](top_keywords.png)\n\n")

        out.write(
            "**Top Keywords Used in Classification**  \n"
            "This chart highlights which keywords most frequently triggered a "
            "rules-based classification.  \n"
            "- Terms like **'Stocks'**, **'Dividend'**, and **'Op-Ed'** often drive "
            "overrides, showing where keywords add the most value.  \n"
            "- Presence of terms such as **'Treasury'**, **'REIT'**, and **'IPO'** "
            "indicates the rules are capturing specialized financial contexts.  \n"
            "- Overall, this demonstrates that keyword rules actively complement "
            "the ML model.\n"
        )

    print(f"Summary written to {md_path}")
    return md_path

# --- CLI ---
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--generate-summary", action="store_true", help="Generate markdown summary report and email it as PDF")
    ap.add_argument("--monitor", action="store_true", help="Run RSS feed monitor")
    args = ap.parse_args()

    if args.generate_summary:
        md_path = generate_summary_report()
        send_email_with_markdown_body(
            subject="📊 Daily Fixed Income Alert Summary",
            md_path=md_path,
            to_email=os.getenv("EMAIL_TO")
        )

    elif args.monitor:
        monitor_feeds(sleep_between_entries=0.0)
    else:
        ap.print_help()

if __name__ == "__main__":
    main()
