import os
import smtplib
from pathlib import Path
from email.message import EmailMessage
from markdown import markdown
from dotenv import load_dotenv

# Load environment variables (EMAIL_FROM, EMAIL_PASSWORD)
ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

def wrap_with_html_template(html_body: str, subject: str) -> str:
    """
    Wraps the HTML body with a styled HTML template for email.
    """
    return f"""\
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>{subject}</title>
    <style>
        body {{
            font-family: Arial, sans-serif;
            color: #333;
            background-color: #f7f7f7;
            padding: 20px;
            line-height: 1.6;
        }}
        h1 {{
            color: #2C3E50;
        }}
        h2 {{
            color: #2C3E50;
            border-bottom: 2px solid #ccc;
            padding-bottom: 4px;
        }}
        h3 {{
            color: #1A5276;
            margin-top: 20px;
        }}
        a {{
            color: #2874A6;
            text-decoration: none;
        }}
        a:hover {{
            text-decoration: underline;
        }}
        .category {{
            margin-bottom: 40px;
        }}
        .footer {{
            font-size: 0.9em;
            color: #777;
            margin-top: 40px;
            text-align: center;
        }}
        hr {{
            border: none;
            border-top: 1px solid #ccc;
            margin: 20px 0;
        }}
    </style>
</head>
<body>
    {html_body}
    <div class="footer">
        Sent via RSS Alert Classifier | {subject}
    </div>
</body>
</html>
"""

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
import smtplib, ssl, os, markdown
from pathlib import Path

def send_email_with_markdown_body(subject: str, md_path: Path, to_email: str):
    md_text = md_path.read_text(encoding="utf-8")
    html_body = markdown.markdown(md_text, extensions=["fenced_code"])
    html_body = html_body.replace("summary_chart.png", "cid:summary_chart")
    html_body = html_body.replace("top_keywords.png", "cid:top_keywords")
    html_body = html_body.replace("confidence_by_category.png", "cid:confidence_chart")

    msg = MIMEMultipart("related")
    msg["Subject"] = subject
    msg["From"] = os.getenv("EMAIL_FROM")
    msg["To"] = to_email

    alt = MIMEMultipart("alternative")
    msg.attach(alt)
    alt.attach(MIMEText(md_text, "plain"))
    alt.attach(MIMEText(html_body, "html"))

    images = {
        "summary_chart": Path("reports/summary_chart.png"),
        "top_keywords": Path("reports/top_keywords.png"),
        "confidence_chart": Path("reports/confidence_by_category.png"),
    }

    for cid, path in images.items():
        if path.exists():
            with open(path, "rb") as f:
                img = MIMEImage(f.read())
                img.add_header("Content-ID", f"<{cid}>")
                img.add_header("Content-Disposition", "inline", filename=path.name)
                msg.attach(img)

    context = ssl.create_default_context()
    with smtplib.SMTP(os.getenv("SMTP_SERVER"), int(os.getenv("SMTP_PORT"))) as server:
        server.starttls(context=context)
        server.login(os.getenv("EMAIL_USER"), os.getenv("EMAIL_PASS"))
        server.sendmail(msg["From"], [msg["To"]], msg.as_string())

    print(f"Email sent to {to_email}")

