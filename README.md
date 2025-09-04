# RSS Alert Classifier with Toast Notifications

This project monitors financial and news RSS feeds in real time, classifies the incoming content using a Hugging Face zero-shot model, and displays categorized desktop toast notifications.

It also logs entries and can generate daily summary reports in Markdown.

---

## Features

- **Windows Toast Alerts** for each classified RSS item
- **Zero-shot classification** with Hugging Face Inference Endpoint
- **Markdown summary report** generated daily
- **CSV logs** per category
- Easy customization via `.env`

---

## Requirements

- Python 3.8+
- Windows OS (for toast notifications)
- Hugging Face Inference Endpoint + Token

---

## Installation

1. Clone the repository:

```bash
git clone https://github.com/yourusername/rss-alert-classifier.git
cd rss-alert-classifier
