import asyncio
import logging

from aiogram import Bot, Dispatcher, BaseMiddleware
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, CallbackQuery, Message

from app.core import config, db, ledger, settings
from app.bot.handlers import admin, cabinet, chat, common, emoji_games, games, hub, menu, promo, stars, wallet
from app.bot.keyboards import MENU_TEXTS
from app.payments import lave, poller


class BanMiddleware(BaseMiddleware):
    """Забаненные игроки не получают ответов бота (админов бан не касается)."""
    async def __call__(self, handler, event, data):
        u = getattr(event, "from_user", None)
        if u and u.id in ledger.banned_users and u.id not in config.ADMIN_IDS:
            if isinstance(event, CallbackQuery):
                await event.answer("Доступ ограничен", show_alert=True)
            elif isinstance(event, Message) and event.chat.type == "private":
                await event.answer("Доступ ограничен.")
            return None
        return await handler(event, data)


class MenuResetMiddleware(BaseMiddleware):
    """Нажатие кнопки главного меню сбрасывает любой незавершённый ввод (сумма, промокод...)."""
    async def __call__(self, handler, event, data):
        t = (event.text or "").strip()
        reset = t in MENU_TEXTS or t.startswith("/") or t.split(" ")[0].lower() in chat.ALIASES
        if reset and data.get("state"):
            await data["state"].clear()
        return await handler(event, data)


async def main():
    logging.basicConfig(level=logging.INFO)
    logging.info("ADMIN_IDS загружено: %d", len(config.ADMIN_IDS))
    await db.init()
    await settings.load()
    await ledger.load_demo()
    await ledger.load_banned()
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.message.outer_middleware(BanMiddleware())
    dp.callback_query.outer_middleware(BanMiddleware())
    dp.message.outer_middleware(MenuResetMiddleware())
    dp.include_routers(stars.router, common.router, admin.router, wallet.router, promo.router, hub.router, cabinet.router,
                       chat.router, menu.router, emoji_games.router, games.router)
    await bot.set_my_commands([
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="play", description="Играть"),
        BotCommand(command="profile", description="Профиль"),
        BotCommand(command="balance", description="Баланс"),
        BotCommand(command="dice", description="Кости: /dice 1 м|б"),
        BotCommand(command="crash", description="Краш: /crash 1"),
        BotCommand(command="mines", description="Мины: /mines 1 3"),
        BotCommand(command="football", description="Футбол: /football 1 гол|мимо"),
        BotCommand(command="cube", description="Куб: /cube 1 чет"),
        BotCommand(command="top", description="Топ"),
        BotCommand(command="referral", description="Реф. программа"),
        BotCommand(command="promo", description="Промокод"),
        BotCommand(command="deposit", description="Пополнить"),
        BotCommand(command="withdraw", description="Вывести"),
        BotCommand(command="commands", description="Все команды"),
        BotCommand(command="cancel", description="Отменить действие"),
    ])
    asyncio.create_task(poller.run(bot))
    asyncio.create_task(lave.start(bot))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
