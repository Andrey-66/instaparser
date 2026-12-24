import asyncio
import logging
import os
import subprocess
import time
from datetime import datetime
from html import escape
from logging.handlers import RotatingFileHandler
from random import uniform

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler

from app_telegram.api.posts import get_posts, update_post
from app_telegram.api.profiles import get_profile
from app_telegram.commands.auth_done import auth_done, chat_id
from app_telegram.commands.force_auth import force_auth
from app_telegram.commands.my_subscriptions import my_subscriptions
from app_telegram.commands.subscribe import subscribe
from app_telegram.commands.start import start
from app_telegram.commands.unsubscribe import unsubscribe
from app_telegram.utils.files import delete_directory, prepare_content
from app_telegram.utils.notify import notify_admin
from app_telegram.utils.send_content import send_content

logger = logging.getLogger(__name__)

# Сколько раз пытаемся отправить один и тот же пост, прежде чем снять его с
# очереди. Нужно, чтобы падение контейнера (например OOM) во время отправки
# медиа не приводило к бесконечному циклу рестартов на одном и том же посте.
MAX_SEND_ATTEMPTS = 3

def setup_logging():
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(),  # Вывод в stdout
            RotatingFileHandler(
                "telegram.log",
                maxBytes=10 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8"
            )
        ]
    )

async def background_monitoring(context):
    """Фоновый мониторинг"""
    try:
        logger.info("Запуск фонового мониторинга...")
        posts = get_posts(is_sent=False, is_downloaded=True)
        bot = context.bot
        for post in posts:
            try:
                instagram_profile_username = post.get("profile_username")
                instagram_profile = get_profile(instagram_profile_username)
                link = post.get('instagram_post_id')
                file = post.get('file_path')
                media_type = post.get('media_type')
                post_id = post.get('id')
                telegram_ids = instagram_profile.get("telegram_ids")
                if not telegram_ids:
                    logger.warning('No recipients for %s', link)
                    continue
                errors_count = post.get('errors_count') or 0
                no_audio = post.get('no_audio', False)
                logger.info(f'Sending post {link}')
                if errors_count >= MAX_SEND_ATTEMPTS:
                    logger.error(f'Post {link} exceeded {MAX_SEND_ATTEMPTS} send attempts, dropping from queue')
                    update_post(post_id, is_downloaded=False)
                    await notify_admin(
                        bot,
                        f"⚠️ Пост {link} не удалось отправить за {MAX_SEND_ATTEMPTS} попыток "
                        f"(контейнер, вероятно, падает при отправке медиа). Снят с очереди."
                    )
                    continue

                # Фиксируем попытку в БД ДО отправки медиа — если контейнер
                # упадёт (например OOM) прямо во время send_content, счётчик
                # уже сохранён и после рестарта пост не уйдёт в бесконечный
                # цикл повторной отправки одного и того же поста.
                if not update_post(post_id, errors_count=errors_count + 1):
                    continue
                try:
                    content = await asyncio.to_thread(prepare_content, file, media_type)
                except (OSError, ValueError, subprocess.TimeoutExpired) as e:
                    logger.error('Invalid content for %s: %s', link, e)
                    update_post(post_id, is_downloaded=False)
                    continue

                labels = {'reel': 'Рилс', 'post': 'Пост', 'story': 'История'}
                header = f"<a href='{escape(link)}'>{labels[media_type]}</a> от {escape(instagram_profile_username)}"
                media_failed = False
                for telegram_id in telegram_ids:
                    logger.info(f'Sending {link} to {telegram_id}')
                    try:
                        await send_content(content, telegram_id, bot, header)
                    except Exception as e:
                        logger.error(f'Failed to send media for {link} to {telegram_id}: {e}')
                        media_failed = True
                        break
                    logger.info(f'Successfully sent post to {telegram_id}')

                    if no_audio:
                        # Отдельным сообщением, не вместе с текстом поста —
                        # чтобы предупреждение не терялось в подписи и было
                        # явно видно, что это не баг воспроизведения. Сбой
                        # отправки самого предупреждения не должен рушить уже
                        # состоявшуюся доставку контента.
                        try:
                            await asyncio.sleep(2)
                            await bot.send_message(
                                chat_id=telegram_id,
                                text="⚠️ Видео без звука — звук отсутствует в источнике "
                                     "или недоступен для скачивания."
                            )
                        except Exception as e:
                            logger.error(f'Failed to send no-audio warning for {link} to {telegram_id}: {e}')

                    await asyncio.sleep(uniform(30, 60))

                if media_failed:
                    update_post(post_id, is_downloaded=False)
                    continue
                # Only release files after the API confirms delivery. The parser owns retries.
                if update_post(post_id, is_sent=True, sent_at=datetime.now().isoformat(),
                               sent_to=', '.join(telegram_ids), errors_count=errors_count):
                    delete_directory(file)
                time.sleep(3)
            except Exception as e:
                logger.error(f"Error while sending post: {e}")
                continue

    except Exception as e:
        logger.error(f"Ошибка в фоновом мониторинге: {e}")


def main():
    load_dotenv()
    setup_logging()
    auth_token = os.getenv("TOKEN")
    application = Application.builder().token(auth_token).read_timeout(30).connect_timeout(30).build()
    job_queue = application.job_queue
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("subscribe", subscribe))
    application.add_handler(CommandHandler("unsubscribe", unsubscribe))
    application.add_handler(CommandHandler("mysubscriptions", my_subscriptions))
    application.add_handler(CommandHandler("auth_done", auth_done))
    application.add_handler(CommandHandler("chatid", chat_id))
    application.add_handler(CommandHandler("force_auth", force_auth))
    job_queue.run_repeating(
        background_monitoring,
        interval=300,
        first=10,
    )
    application.run_polling(allowed_updates=Update.ALL_TYPES, timeout=30)

if __name__ == "__main__":
    main()
