"""Общие помощники интерфейса."""
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from app.core import ledger


async def show(x: Message | CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None):
    """Сообщение → новое сообщение; кнопка → правим текущее (если нельзя, например баннер-фото, шлём новое)."""
    if isinstance(x, CallbackQuery):
        try:
            return await x.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return None
            return await x.message.answer(text, reply_markup=kb)
    return await x.answer(text, reply_markup=kb)


async def ensure_user(u) -> None:
    name = u.full_name + (f" @{u.username}" if u.username else "")
    await ledger.get_or_create_user(u.id, name, u.username, None, bool(u.is_premium))
