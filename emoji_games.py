"""Игры на анимированных эмодзи Telegram: футбол, баскетбол, куб, боулинг, дартс, слоты.
Исход определяет Telegram (sendDice), бот на него не влияет."""
import asyncio
import html
import logging

from aiogram import Bot, Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton as B

from app.core import config, ledger, settings
from app.core.config import fmt
from app.games import tgdice
from app.bot.handlers.games import _bal, bet_error, cap, edge_even, tag

router = Router()
log = logging.getLogger(__name__)
busy: set[int] = set()                       # один бросок за раз на игрока

EMOJI = tgdice.EMOJI
TITLE = {"football": "⚽ Футбол", "basket": "🏀 Баскетбол", "cube": "🎲 Куб", "bowling": "🎳 Боулинг",
         "darts": "🎯 Дартс", "slots": "🎰 Слоты"}
WAIT = {"football": 4.5, "basket": 4.5, "cube": 3.5, "bowling": 4.0, "darts": 3.5, "slots": 3.5}
GAMES_RE = "football|basket|cube|bowling|darts|slots"


def label(game: str, choice: str) -> str:
    if choice in ("goal", "miss"):
        return {"football": {"goal": "гол", "miss": "мимо"}, "basket": {"goal": "попал", "miss": "мимо"}}[game][choice]
    names = {"spin": "прокрут", "lt": "1-3", "gt": "4-6", "even": "чёт", "odd": "нечёт"}
    if choice in names:
        return names[choice]
    if choice == "n6" and game == "bowling":
        return "страйк (6)"
    if choice == "n6" and game == "darts":
        return "яблочко (6)"
    return f"число {choice[1:]}"


def options(game: str):
    """Ряды вариантов: (текст, исход, стиль кнопки)."""
    if game == "football":
        return [[("⚽ Гол", "goal", "success"), ("🧤 Мимо", "miss", "danger")]]
    if game == "basket":
        return [[("🏀 Попал", "goal", "success"), ("🙅 Мимо", "miss", "danger")]]
    if game == "slots":
        return [[("🎰 Крутить", "spin", "danger")]]
    rows = []
    if game == "bowling":
        rows.append([("🎳 Страйк (6)", "n6", "danger")])
    elif game == "darts":
        rows.append([("🎯 Яблочко (6)", "n6", "danger")])
    rows += [[("⬆️ 4-6", "gt", "primary"), ("⬇️ 1-3", "lt", "primary")],
             [("Чёт", "even", "success"), ("Нечёт", "odd", "danger")]]
    if game == "cube":
        rows.append([(str(i), f"n{i}", "primary") for i in range(1, 7)])
    return rows


def build_rows(game: str, cb, amt: int):
    """Кнопки исходов. cb(choice) → callback_data. Используется и в личке, и в группах."""
    e = edge_even()
    out = []
    for row in options(game):
        r = []
        for text, choice, style in row:
            if game == "slots":
                t = f"🎰 Крутить · {fmt(amt)} {config.CUR}"
            elif game == "cube" and choice.startswith("n"):
                t = text                                  # числа: икс показан в заголовке
            else:
                t = f"{text} · x{tgdice.mult(game, choice, e):.2f}"
            r.append(B(text=t, callback_data=cb(choice), style=style))
        out.append(r)
    return out


def rules_line(game: str) -> str:
    e = edge_even()
    if game == "slots":
        return ("🎰 777 x25 · BAR x8 · 🍇 x5 · 🍋 x5 · две семёрки x1 (возврат). "
                f"Возврат игрокам {tgdice.slots_rtp() * 100:.0f}%.")
    if game in ("football", "basket"):
        return (f"{'⚽ Гол' if game == 'football' else '🏀 Попал'} x{tgdice.mult(game, 'goal', e):.2f}, "
                f"мимо x{tgdice.mult(game, 'miss', e):.2f}.")
    extra = " Страйк = 6." if game == "bowling" else " Яблочко = 6." if game == "darts" else ""
    return (f"1-3 / 4-6 / чёт / нечёт x{tgdice.mult(game, 'lt', e):.2f}, "
            f"точное число x{tgdice.mult(game, 'n1', e):.2f}.{extra}")


def again_kb(game: str, amt: int, choice: str) -> InlineKeyboardMarkup:
    row = [B(text="🔁 Повторить", callback_data=f"tg:{game}:{amt}:{choice}", style="success")]
    if amt * 2 <= settings.get_int("max_bet"):
        row.append(B(text=f"⬆️ x2 · {fmt(amt * 2)}", callback_data=f"tg:{game}:{amt * 2}:{choice}", style="primary"))
    return InlineKeyboardMarkup(inline_keyboard=[
        row, [B(text="🎛 Другой исход", callback_data=f"tgs:{game}"), B(text="🎮 Центр", callback_data="games")]])


def _who(group: bool, name: str | None) -> str:
    return f"👤 {html.escape(name)}\n" if group and name else ""


async def play(bot: Bot, chat_id: int, uid: int, name: str | None, amt: int, game: str, choice: str,
               group: bool) -> tuple[str | None, str]:
    """Возвращает (ошибка | None, текст результата)."""
    if game not in EMOJI or not tgdice.valid_choice(game, choice):
        return "Неверный выбор", ""
    if err := bet_error(amt):
        return err, ""
    if uid in busy:
        return "Подождите, бросок ещё идёт", ""
    if not await ledger.debit(uid, amt, "bet", game):
        return "Недостаточно средств", ""
    busy.add(uid)
    try:
        try:
            msg = await bot.send_dice(chat_id, emoji=EMOJI[game])
        except Exception:
            log.exception("send_dice")
            await ledger.credit(uid, amt, "win", f"{game}_refund")
            return "Не удалось бросить, ставка возвращена", ""
        value = msg.dice.value
        await asyncio.sleep(WAIT[game])
        if game == "slots":
            m = tgdice.slots_mult(value)
            payout = cap(int(amt * m))
            head = f"🎰 {tgdice.slots_text(value)}" + ("  🎉 ДЖЕКПОТ!" if m >= 25 else "  ✨ тройка!" if m >= 5 else
                                                       "  ↩️ две семёрки" if m == 1 else "")
            bet_line = f"Ставка {fmt(amt)} {config.CUR}"
        else:
            m = tgdice.mult(game, choice, edge_even())
            won = tgdice.win(game, choice, value)
            payout = cap(int(amt * m)) if won else 0
            if game == "football":
                head = f"⚽ {'ГОЛ!' if value in tgdice.GOAL_VALUES else 'Мимо'}"
            elif game == "basket":
                head = f"🏀 {'Попал!' if value in tgdice.GOAL_VALUES else 'Мимо'}"
            else:
                head = f"{EMOJI[game]} Выпало <b>{value}</b>"
            bet_line = f"Ставка: {label(game, choice)} · {fmt(amt)} {config.CUR}"
        if payout:
            await ledger.credit(uid, payout, "win", game)
        await ledger.log_round(uid, game, amt, payout, "telegram-dice", f"{EMOJI[game]}:{value}", msg.message_id)
    finally:
        busy.discard(uid)
    if payout > amt:
        res = f"✅ Выигрыш <b>{fmt(payout)} {config.CUR}</b>"
    elif payout == amt:
        res = f"↩️ Возврат {fmt(payout)} {config.CUR}"
    else:
        res = f"❌ Проигрыш {fmt(amt)} {config.CUR}"
    return None, f"{_who(group, name)}{tag(uid)}{head}\n{bet_line}\n{res}\nБаланс: {await _bal(uid)} {config.CUR}"


@router.callback_query(F.data.regexp(rf"^tg:({GAMES_RE}):\d+:\w+$"))
async def tg_play(c: CallbackQuery):
    _, game, amt, choice = c.data.split(":")
    amt = int(amt)
    await c.answer()
    if err := bet_error(amt):
        return await c.message.answer(f"⚠️ {err}")
    await ledger.set_bet(c.from_user.id, amt)
    await c.message.edit_text(f"{EMOJI[game]} Бросаем... <b>{fmt(amt)} {config.CUR}</b> · {label(game, choice)}")
    err, text = await play(c.bot, c.message.chat.id, c.from_user.id, None, amt, game, choice, group=False)
    if err:
        return await c.message.edit_text(f"⚠️ {err}", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            B(text="🎮 Центр", callback_data="games")]]))
    await c.message.answer(text, reply_markup=again_kb(game, amt, choice))
