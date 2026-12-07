from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton as B
from app.core import config, settings

# style: "primary" (синяя), "success" (зелёная), "danger" (красная): цветные кнопки Bot API 9.4+.
# Если клиент не поддерживает, кнопка просто будет обычной.


def kb(text: str, style: str | None = None) -> KeyboardButton:
    return KeyboardButton(text=text, **({"style": style} if style else {}))


main_kb = ReplyKeyboardMarkup(resize_keyboard=True, input_field_placeholder="Liberal Gram 🎰", keyboard=[
    [kb("🎮 Играть", "primary"), kb("💳 Касса", "success"), kb("👤 Кабинет")],
])
MENU_TEXTS = {b.text for row in main_kb.keyboard for b in row}


def games_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text="🚀 КРАШ · до x1000", callback_data="pick:crash", style="danger")],
        [B(text="⚽ Футбол", callback_data="pick:football", style="success"),
         B(text="🎲 Куб", callback_data="pick:cube", style="primary")],
        [B(text="💣 Мины", callback_data="pick:mines", style="danger"),
         B(text="🎯 Кости 50/50", callback_data="pick:dice", style="primary")],
        [B(text="💰 Пополнить баланс", callback_data="dep", style="success")],
    ])


def bets_kb(game: str):
    lo, hi = settings.get_int("min_bet"), settings.get_int("max_bet")
    btns = [B(text=f"🪙 {config.fmt(a)}", callback_data=f"bet:{game}:{a}", style="primary")
            for a in config.BET_PRESETS if lo <= a <= hi]
    rows = [btns[i:i + 3] for i in range(0, len(btns), 3)]
    rows.append([B(text="← Назад", callback_data="games")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def profile_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text="📊 Статистика", callback_data="stats:all", style="primary"),
         B(text="💳 Касса", callback_data="cashier", style="success")],
        [B(text="🎁 Промокод", callback_data="promo"), B(text="📄 Мои заявки", callback_data="myreqs")],
        [B(text="← Кабинет", callback_data="cab")]])
