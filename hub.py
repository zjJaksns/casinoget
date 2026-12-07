"""Игровой центр: сохранённая ставка, Telegram-игры, мои игры, правила."""
from aiogram import Router, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton as B

from app.core import config, db, ledger, settings
from app.core.config import fmt, to_micro
from app.games import tgdice
from app.bot.handlers import emoji_games
from app.bot.handlers.games import edge, edge_even, tag
from app.bot.ui import ensure_user, show

router = Router()
ICON = {"crash": "🚀", "mines": "💣", "dice": "🎯", "football": "⚽", "basket": "🏀", "cube": "🎲",
        "bowling": "🎳", "darts": "🎯", "slots": "🎰"}


class HubS(StatesGroup):
    bet = State()


def bet_row(screen: str, bet: int):
    return [B(text="½", callback_data=f"bs:half:{screen}"),
            B(text=f"✏️ Ставка · {fmt(bet)}", callback_data=f"bs:set:{screen}", style="primary"),
            B(text="x2", callback_data=f"bs:x2:{screen}")]


async def _head(uid: int):
    return fmt(await ledger.balance(uid)), await ledger.get_bet(uid)


# ───────── экраны ─────────
async def screen_hub(uid: int):
    bal, bet = await _head(uid)
    text = (f"{tag(uid)}🎰 <b>LIBERAL GRAM · Игровой центр</b>\n\n"
            f"💰 Баланс: <b>{bal} {config.CUR}</b>\n🎯 Ставка: <b>{fmt(bet)} {config.CUR}</b>\n\nВыбирай игру 👇")
    rows = [
        [B(text="🚀 Краш · до x1000", callback_data=f"bet:crash:{bet}", style="danger")],
        [B(text="💣 Мины", callback_data=f"bet:mines:{bet}", style="primary"),
         B(text="🎯 Кости 50/50", callback_data=f"bet:dice:{bet}", style="primary")],
        [B(text="🎲 Telegram игры", callback_data="tgm", style="success")],
        [B(text="🎰 Слоты · до x25", callback_data=f"tg:slots:{bet}:spin", style="danger")],
        bet_row("hub", bet),
        [B(text="📊 Мои игры", callback_data="mygames"), B(text="📖 Правила", callback_data="rules")],
    ]
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


async def screen_tgm(uid: int):
    bal, bet = await _head(uid)
    m = tgdice.mult("cube", "lt", edge_even())
    text = (f"{tag(uid)}🎲 <b>Telegram игры</b>\n\n💰 Баланс: <b>{bal} {config.CUR}</b>\n"
            f"🎯 Ставка: <b>{fmt(bet)} {config.CUR}</b>\n\n"
            "Исход определяет сам Telegram: повлиять на него никто не может.\n"
            "Быстрый кубик: жми исход, а эмодзи ниже открывают другие игры 👇")
    rows = [
        [B(text=f"⬆️ Больше · x{m:.2f}", callback_data=f"tg:cube:{bet}:gt", style="primary"),
         B(text=f"⬇️ Меньше · x{m:.2f}", callback_data=f"tg:cube:{bet}:lt", style="primary")],
        [B(text=f"Чёт · x{m:.2f}", callback_data=f"tg:cube:{bet}:even", style="success"),
         B(text=f"Нечёт · x{m:.2f}", callback_data=f"tg:cube:{bet}:odd", style="danger")],
        [B(text="🎰 Слоты · до x25", callback_data=f"tg:slots:{bet}:spin", style="danger")],
        [B(text=e, callback_data=f"tgs:{g}") for g, e in
         (("basket", "🏀"), ("football", "⚽"), ("bowling", "🎳"), ("darts", "🎯"), ("cube", "🎲"))],
        bet_row("tgm", bet),
        [B(text="📖 Правила", callback_data="rules"), B(text="← Центр", callback_data="games")],
    ]
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


async def screen_game(uid: int, game: str):
    bal, bet = await _head(uid)
    text = (f"{tag(uid)}{emoji_games.TITLE[game]}\n\n💰 Баланс: <b>{bal} {config.CUR}</b>\n"
            f"🎯 Ставка: <b>{fmt(bet)} {config.CUR}</b>\n\n{emoji_games.rules_line(game)}\n\nВыбирай исход 👇")
    rows = emoji_games.build_rows(game, lambda ch: f"tg:{game}:{bet}:{ch}", bet)
    rows += [bet_row(f"tgs-{game}", bet), [B(text="← Telegram игры", callback_data="tgm")]]
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


async def render(uid: int, screen: str):
    if screen == "tgm":
        return await screen_tgm(uid)
    if screen.startswith("tgs-") and screen[4:] in tgdice.EMOJI:
        return await screen_game(uid, screen[4:])
    return await screen_hub(uid)


# ───────── вход ─────────
@router.message(F.text == "🎮 Играть")
@router.message(Command("play"), F.chat.type == "private")
async def open_hub_msg(m: Message):
    await ensure_user(m.from_user)
    text, kb = await screen_hub(m.from_user.id)
    await show(m, text, kb)


@router.callback_query(F.data == "games")
async def open_hub_cb(c: CallbackQuery):
    await c.answer()
    text, kb = await screen_hub(c.from_user.id)
    await show(c, text, kb)


@router.callback_query(F.data == "tgm")
async def open_tgm(c: CallbackQuery):
    await c.answer()
    text, kb = await screen_tgm(c.from_user.id)
    await show(c, text, kb)


@router.callback_query(F.data.regexp(r"^tgs:(football|basket|cube|bowling|darts|slots)$"))
async def open_game(c: CallbackQuery):
    await c.answer()
    text, kb = await screen_game(c.from_user.id, c.data.split(":")[1])
    await show(c, text, kb)


# ───────── ставка ─────────
@router.callback_query(F.data.regexp(r"^bs:(half|x2|min|max):[\w-]+$"))
async def bet_adjust(c: CallbackQuery):
    _, act, screen = c.data.split(":")
    uid = c.from_user.id
    cur = await ledger.get_bet(uid)
    new = {"half": cur // 2, "x2": cur * 2, "min": 0, "max": 10 ** 15}[act]
    new = await ledger.set_bet(uid, new)
    if new == cur:
        return await c.answer("Это предел ставки", show_alert=False)
    await c.answer()
    text, kb = await render(uid, screen)
    await show(c, text, kb)


@router.callback_query(F.data.regexp(r"^bs:set:[\w-]+$"))
async def bet_set_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(HubS.bet)
    await state.update_data(screen=c.data.split(":")[2])
    lo, hi = settings.get_int("min_bet"), settings.get_int("max_bet")
    await c.message.answer(f"✏️ Введите ставку в {config.CUR}: от {fmt(lo)} до {fmt(hi)} (или /cancel).")
    await c.answer()


@router.message(StateFilter(HubS.bet))
async def bet_set_value(m: Message, state: FSMContext):
    amt = to_micro(m.text or "")
    lo, hi = settings.get_int("min_bet"), settings.get_int("max_bet")
    if not amt or amt < lo or amt > hi:
        return await m.answer(f"Введите число от {fmt(lo)} до {fmt(hi)}.")
    await ledger.set_bet(m.from_user.id, amt)
    screen = (await state.get_data()).get("screen", "hub")
    await state.clear()
    text, kb = await render(m.from_user.id, screen)
    await show(m, text, kb)


# ───────── мои игры / правила ─────────
BACK = InlineKeyboardMarkup(inline_keyboard=[[B(text="← Центр", callback_data="games")]])


@router.callback_query(F.data == "mygames")
async def my_games(c: CallbackQuery):
    await c.answer()
    async with db.pool.acquire() as conn:
        rows = await conn.fetch("SELECT game, bet, payout, created_at FROM rounds WHERE user_id=$1 "
                                "ORDER BY id DESC LIMIT 12", c.from_user.id)
    lines = []
    for r in rows:
        mark = "✅" if r["payout"] > r["bet"] else "↩️" if r["payout"] == r["bet"] else "❌"
        lines.append(f"{mark} {ICON.get(r['game'], '🎮')} {fmt(r['bet'])} → {fmt(r['payout'])}  "
                     f"<i>{r['created_at']:%d.%m %H:%M}</i>")
    await show(c, "📊 <b>Мои игры</b>\n\n" + ("\n".join(lines) or "Пока нет сыгранных раундов."), BACK)


def rules_text() -> str:
    e, ee = edge(), edge_even()
    return (
        "📖 <b>Правила Liberal Gram</b>\n\n"
        f"🎯 Ставка сохраняется, меняй её кнопками ½ / x2 или вводом.\n"
        f"🏆 Выигрыш за одну ставку не больше {fmt(settings.get_int('max_win'))} {config.CUR}.\n\n"
        "<b>Возврат игрокам (RTP)</b>\n"
        f"• 🚀 Краш и 💣 Мины: {(1 - e) * 100:.0f}%\n"
        f"• 🎯 Кости, 🎲 Куб, 🎳 Боулинг, 🎯 Дартс, ⚽ Футбол, 🏀 Баскетбол: x{(1 - ee) * 2:.2f} на шансе 50% "
        f"({(1 - ee) * 100:.0f}%)\n"
        f"• 🎰 Слоты: {tgdice.slots_rtp() * 100:.0f}%\n\n"
        f"💸 Пополнения и бонусы нужно отыграть ставками в x{float(settings.get('wager_mult')):g}, затем открывается вывод "
        f"(от {fmt(settings.get_int('min_withdraw'))} {config.CUR}).\n\n"
        "🔐 Краш, мины и кости честные по системе provably fair (раздел «Честность»). В играх на эмодзи "
        "исход определяет сервер Telegram.\n\n<i>18+ · играйте ответственно</i>")


@router.callback_query(F.data == "rules")
async def rules(c: CallbackQuery):
    await c.answer()
    await show(c, rules_text(), BACK)
