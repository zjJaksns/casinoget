from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton as B
from app.core import config

main_kb = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
    [KeyboardButton(text="✨ Играть")],
    [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="🫂 Пригласить друга")],
    [KeyboardButton(text="🏆 Топ"), KeyboardButton(text="🎁 Промокод")],
    [KeyboardButton(text="🔐 Честность")],
])
MENU_TEXTS = {b.text for row in main_kb.keyboard for b in row}


def games_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text="🚀 Краш", callback_data="pick:crash")],
        [B(text="🎲 Кости 50/50", callback_data="pick:dice"), B(text="💣 Мины", callback_data="pick:mines")],
        [B(text="⚽ Футбол", callback_data="pick:football"), B(text="🎲 Куб", callback_data="pick:cube")],
    ])


def bets_kb(game: str):
    row = [B(text=config.fmt(a), callback_data=f"bet:{game}:{a}") for a in config.BET_PRESETS]
    return InlineKeyboardMarkup(inline_keyboard=[row, [B(text="← К играм", callback_data="games")]])


def profile_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text="💰 Пополнить", callback_data="dep"), B(text="↑ Вывести", callback_data="wd")],
        [B(text="🎁 Промокод", callback_data="promo"), B(text="📄 Мои заявки", callback_data="myreqs")]])
