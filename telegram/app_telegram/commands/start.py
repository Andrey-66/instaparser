import asyncio

from telegram.constants import ChatType

from app_telegram.api.telegram_users import get_telegram_user, redeem_invite


async def start(update, context):
    if update.effective_chat.type != ChatType.PRIVATE:
        return
    user = update.effective_user
    if len(context.args) == 1:
        status = await asyncio.to_thread(
            redeem_invite, user.id, user.username, context.args[0], context.bot.token,
        )
        if status == 200:
            await update.message.reply_text('✅ Доступ получен! Используйте /subscribe <username> для подписки.')
        elif status in (400, 410):
            await update.message.reply_text('Ссылка недействительна или уже использована.')
        else:
            await update.message.reply_text('Не удалось активировать приглашение. Попробуйте ещё раз.')
        return
    telegram_user = await asyncio.to_thread(get_telegram_user, user.id)
    if telegram_user.get('is_active'):
        await update.message.reply_text('Доступ активен. Используйте /subscribe <username> и /mysubscriptions.')
    else:
        await update.message.reply_text('Для доступа к боту запросите ссылку-приглашение у администратора.')
