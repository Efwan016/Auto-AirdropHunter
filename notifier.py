import json
import os
import urllib.error
import urllib.request
from pathlib import Path


DEFAULT_NOTIFIER_FILE = Path(__file__).resolve().parent / "config" / "telegram_notifier.json"
BOT_TOKEN_ENV = "TELEGRAM_BOT_TOKEN"
USER_CHAT_ID_ENV = "TELEGRAM_USER_CHAT_ID"


def load_notifier_settings():
    """Load Telegram bot token and user chat ID from env or local JSON."""
    bot_token = os.environ.get(BOT_TOKEN_ENV)
    user_chat_id = os.environ.get(USER_CHAT_ID_ENV)

    if not bot_token or not user_chat_id:
        if DEFAULT_NOTIFIER_FILE.exists():
            try:
                data = json.loads(DEFAULT_NOTIFIER_FILE.read_text(encoding="utf-8"))
                bot_token = bot_token or data.get("bot_token")
                user_chat_id = user_chat_id or data.get("user_chat_id")
            except json.JSONDecodeError:
                pass

    return bot_token, user_chat_id


def send_telegram_message(bot_token, chat_id, text):
    """Send a plain text message via Telegram Bot API."""
    if not bot_token or not chat_id:
        print("[NOTIFIER] Telegram not configured. Skipping send.")
        return False

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = json.dumps({
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True,
    }).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            response_body = json.loads(response.read().decode("utf-8"))
            if response_body.get("ok"):
                print("[NOTIFIER] Telegram report sent.")
                return True
            print("[NOTIFIER] Telegram API returned not ok:", response_body)
            return False
    except urllib.error.URLError as error:
        print("[NOTIFIER] Failed to send Telegram message:", error)
        return False
    except Exception as error:
        print("[NOTIFIER] Unexpected notifier error:", error)
        return False
