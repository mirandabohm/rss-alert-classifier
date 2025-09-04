from pathlib import Path
from email_utils import send_email_with_markdown_body
import os
from dotenv import load_dotenv

# Load the .env file
load_dotenv()

def main():
    md_path = Path("reports/summary_2025-09-03.md")  # or whatever path exists
    send_email_with_markdown_body(
        subject="📊 Test Email Summary",
        md_path=md_path,
        to_email=os.getenv("EMAIL_TO")
    )

if __name__ == "__main__":
    main()
