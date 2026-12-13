import os
import logging

import requests

logger = logging.getLogger(__name__)


def notify_admin(message: str):
    _send_notification(os.getenv("ADMIN_TELEGRAM_ID"), message)


def notify_auth_chat(message: str):
    chat_id = os.getenv("AUTH_TELEGRAM_CHAT_ID") or os.getenv("ADMIN_TELEGRAM_ID")
    _send_notification(chat_id, message)


def _send_notification(chat_id: str | None, message: str):
    token = os.getenv("TELEGRAM_TOKEN")
    if not token or not chat_id:
        logger.warning("Telegram token or destination chat ID missing, skipping notification")
        return
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": message},
            timeout=10,
        )
        if not response.ok:
            logger.error(f"Failed to notify admin: {response.text}")
    except Exception as e:
        logger.error(f"Failed to notify admin: {e}")
