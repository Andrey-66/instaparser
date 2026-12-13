import os
import logging

from telegram import Chat, Update
from telegram.ext import ContextTypes

AUTH_DONE_FILE = "/content/.auth_done"

logger = logging.getLogger(__name__)


async def auth_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    message = update.effective_message
    if chat is None or message is None:
        return

    auth_chat_id = os.getenv("AUTH_TELEGRAM_CHAT_ID")
    if auth_chat_id:
        authorized = chat.type in (Chat.GROUP, Chat.SUPERGROUP) and str(chat.id) == auth_chat_id
    else:
        authorized = chat.type == Chat.PRIVATE and str(chat.id) == os.getenv("ADMIN_TELEGRAM_ID")

    if not authorized:
        await message.reply_text("❌ Нет доступа.")
        return

    try:
        with open(AUTH_DONE_FILE, 'w') as f:
            f.write('done')
        await message.reply_text("✅ Сигнал получен. Парсер сохранит куки и продолжит работу.")
        logger.info("auth_done signal written from chat %s", chat.id)
    except Exception as e:
        logger.error(f"Failed to write auth_done signal: {e}")
        await message.reply_text("❌ Не удалось записать сигнал.")


async def chat_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    message = update.effective_message
    if chat is not None and message is not None:
        await message.reply_text(f"ID этого чата: {chat.id}")
