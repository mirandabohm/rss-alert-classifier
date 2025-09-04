# test_preview.py
from email_utils import build_html_email
from pathlib import Path

html = build_html_email(Path("reports/summary_2025-09-03.md"))
Path("preview.html").write_text(html, encoding="utf-8")

import webbrowser
webbrowser.open("preview.html")
