"""Футбол ⚽ и куб 🎲 на анимированных эмодзи Telegram: исход определяет Telegram (sendDice)."""
import asyncio
import logging

from aiogram import Bot, Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton as B

from app.core import config, ledger
from app.core.config import fmt
from app.games import tgdice
from app.bot.handlers.games import _bal, bet_error, edge, tag, who
from app.bot.keyboards import bets_kb

router = Router()
log = logging.getLogger(__name__)
busy: set[int] = set()                       # один бросок за раз на игрока

EMOJI = {"football": "⚽", "cube": "🎲"}
WAIT = {"football": 4.5, "cube": 3.5}        # ждём конец анимации, чтобы не раскрыть результат раньше времени
CHOICE_NAME = {"goal": "гол", "miss": "мимо", "lt": "меньше 4", "gt": "больше 3", "even": "чёт", "odd": "нечёт",
               **{f"n{i}": f"число {i}" for i in range(1, 7)}}


def football_kb(amt: int) -> InlineKeyboardMarkup:
    e = edge()
    return InlineKeyboardMarkup(inline_keyboard=[[
        B(text=f"⚽ Гол x{tgdice.football_mult('goal', e):.2f}", callback_data=f"fb:{amt}:goal"),
        B(text=f"🧤 Мимо x{tgdice.football_mult('miss', e):.2f}", callback_data=f"fb:{amt}:miss")]])


def cube_kb(amt: int) -> InlineKeyboardMarkup:
    m = tgdice.cube_mult("lt", edge())
    rows = [[B(text=f"⬇️ 1-3 x{m:.2f}", callback_data=f"cb:{amt}:lt"), B(text=f"⬆️ 4-6 x{m:.2f}", callback_data=f"cb:{amt}:gt")],
            [B(text=f"Чёт x{m:.2f}", callback_data=f"cb:{amt}:even"), B(text=f"Нечёт x{m:.2f}", callback_data=f"cb:{amt}:odd")],
            [B(text=str(i), callback_data=f"cb:{amt}:n{i}") for i in range(1, 7)]]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def again_kb(game: str, amt: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        B(text="🔁 Ещё раз", callback_data=f"bet:{game}:{amt}"), B(text="← К играм", callback_data="games")]])


async def play(bot: Bot, chat_id: int, uid: int, name: str | None, amt: int, game: str, choice: str,
               group: bool) -> tuple[str | None, str]:
    """Возвращает (ошибка | None, текст результата)."""
    if err := bet_error(amt):
        return err, ""
    ok = choice in ("goal", "miss") if game == "football" else tgdice.valid_cube(choice)
    if not ok:
        return "Неверный выбор", ""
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
        e = edge()
        if game == "football":
            win, mult = tgdice.football_win(choice, value), tgdice.football_mult(choice, e)
            head = f"⚽ {'ГОЛ!' if value in tgdice.FOOTBALL_GOAL else 'Мимо'}"
        else:
            win, mult = tgdice.cube_win(choice, value), tgdice.cube_mult(choice, e)
            head = f"🎲 Выпало <b>{value}</b>"
        payout = int(amt * mult) if win else 0
        if payout:
            await ledger.credit(uid, payout, "win", game)
        await ledger.log_round(uid, game, amt, payout, "telegram-dice", f"{EMOJI[game]}:{value}", msg.message_id)
    finally:
        busy.discard(uid)
    res = f"✅ Выигрыш {fmt(payout)} {config.CUR}" if win else f"❌ Проигрыш {fmt(amt)} {config.CUR}"
    return None, (f"{who_header(group, name)}{tag(uid)}{head}\nСтавка: {CHOICE_NAME[choice]} · {fmt(amt)} {config.CUR}\n"
                  f"{res}\nБаланс: {await _bal(uid)} {config.CUR}")


def who_header(group: bool, name: str | None) -> str:
    import html
    return f"👤 {html.escape(name)}\n" if group and name else ""


# ───────── меню в личке (перехватывает pick:/bet: для этих игр раньше games.py) ─────────
@router.callback_query(F.data.regexp(r"^pick:(football|cube)$"))
async def pick(c: CallbackQuery):
    game = c.data.split(":")[1]
    e = edge()
    info = (f"⚽ <b>Футбол</b>: гол x{tgdice.football_mult('goal', e):.2f}, мимо x{tgdice.football_mult('miss', e):.2f}."
            if game == "football" else
            f"🎲 <b>Куб</b>: 1-3 / 4-6 / чёт / нечёт x{tgdice.cube_mult('lt', e):.2f}, точное число x{tgdice.cube_mult('n1', e):.2f}.")
    await c.message.edit_text(f"{tag(c.from_user.id)}{info}\nИсход определяет Telegram.\n"
                              f"Баланс: {await _bal(c.from_user.id)} {config.CUR}\n\nВыберите ставку:",
                              reply_markup=bets_kb(game))
    await c.answer()


@router.callback_query(F.data.regexp(r"^bet:(football|cube):\d+$"))
async def bet(c: CallbackQuery):
    _, game, amt = c.data.split(":")
    amt = int(amt)
    if err := bet_error(amt):
        return await c.answer(err, show_alert=True)
    kb = football_kb(amt) if game == "football" else cube_kb(amt)
    await c.message.edit_text(f"Ставка {fmt(amt)} {config.CUR}. Выберите исход:", reply_markup=kb)
    await c.answer()


async def _private_play(c: CallbackQuery, game: str, amt: int, choice: str):
    await c.answer()
    await c.message.edit_text(f"{EMOJI[game]} Бросаем... ставка {fmt(amt)} {config.CUR} · {CHOICE_NAME.get(choice, choice)}")
    err, text = await play(c.bot, c.message.chat.id, c.from_user.id, None, amt, game, choice, group=False)
    if err:
        return await c.message.answer(f"⚠️ {err}")
    await c.message.answer(text, reply_markup=again_kb(game, amt))


@router.callback_query(F.data.regexp(r"^fb:\d+:(goal|miss)$"))
async def fb(c: CallbackQuery):
    _, amt, choice = c.data.split(":")
    await _private_play(c, "football", int(amt), choice)


@router.callback_query(F.data.regexp(r"^cb:\d+:(lt|gt|even|odd|n[1-6])$"))
async def cb(c: CallbackQuery):
    _, amt, choice = c.data.split(":")
    await _private_play(c, "cube", int(amt), choice)
