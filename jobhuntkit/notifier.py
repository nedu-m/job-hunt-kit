import os
import requests


def send_telegram(jobs: list[dict]) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id or not jobs:
        return False

    lines = [f"<b>{len(jobs)} new job(s)</b>"]
    for job in jobs[:10]:
        title = (job.get("title") or "Untitled")[:80]
        url = job.get("url") or ""
        lines.append(f"- <a href='{url}'>{title}</a>")
    if len(jobs) > 10:
        lines.append(f"...and {len(jobs) - 10} more")

    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": "\n".join(lines),
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=10,
        )
        return response.status_code == 200
    except requests.RequestException:
        return False
