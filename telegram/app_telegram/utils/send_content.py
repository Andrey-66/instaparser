import logging
from html import escape

from telegram import InputMediaPhoto, InputMediaVideo

logger = logging.getLogger(__name__)


async def send_content(content, telegram_id, bot, header):
    photos, videos, caption = content
    separate_caption = ''
    # Keep the link and the first attachment in the same Telegram request.
    if len((header + caption).encode('utf-16-le')) // 2 >= 1000:
        separate_caption = caption
        caption = ''
    caption = header + ('\n\n' + escape(caption) if caption else '')

    # PTB reads the files into InputFile here, before the first Telegram request.
    media = []
    for path in photos:
        with path.open('rb') as stream:
            media.append(InputMediaPhoto(stream))
    for path in videos:
        with path.open('rb') as stream:
            media.append(InputMediaVideo(stream))
    if not media:
        raise ValueError('No media to send')

    for offset in range(0, len(media), 10):
        chunk = media[offset:offset + 10]
        if len(chunk) > 1:
            await bot.send_media_group(chat_id=telegram_id, media=chunk, caption=caption, parse_mode='HTML')
        elif isinstance(chunk[0], InputMediaPhoto):
            await bot.send_photo(chat_id=telegram_id, photo=chunk[0].media, caption=caption, parse_mode='HTML')
        else:
            await bot.send_video(chat_id=telegram_id, video=chunk[0].media, caption=caption, parse_mode='HTML')
        caption = ''

    if separate_caption:
        for i in range(0, len(separate_caption), 4000):
            part = separate_caption[i:i + 4000]
            await bot.send_message(chat_id=telegram_id, text=part)
            logger.info(f'Отправил часть описания отдельно:\n{part}')
