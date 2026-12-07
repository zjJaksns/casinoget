"""Игры. Работают и в личке (кнопки), и в группах (команды в chat.py).
Все кнопки несут id владельца игры: чужой клик в группе игнорируется."""
import asyncio
import html
import time
from dataclasses import dataclass, field

from aiogram import Router, F
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton as B

from app.core import config, db, ledger, settings
from app.core.config import fmt
from app.core.fair import seed_hash
from app.games import crash, dice, mines
from app.bot.keyboards import bets_kb
from app.bot.state import crash_games

router = Router()


def edge() -> float:
    return float(settings.get("house_edge"))


def cap(payout: int) -> int:
    """Потолок выигрыша за одну ставку (настройка max_win в админке)."""
    return min(payout, settings.get_int("max_win"))


def edge_even() -> float:
    """Комиссия для игр 50/50 (кости, куб, футбол) считается из множителя mult_even:
    икс x1.6 на шансе 50% = комиссия 20%."""
    m = min(max(float(settings.get("mult_even")), 1.0), 1.98)
    return 1 - m / 2


def again_kb_generic(game: str, amt: int) -> InlineKeyboardMarkup:
    row = [B(text="🔁 Повторить", callback_data=f"bet:{game}:{amt}", style="success")]
    if amt * 2 <= settings.get_int("max_bet"):
        row.append(B(text=f"⬆️ x2 · {fmt(amt * 2)}", callback_data=f"bet:{game}:{amt * 2}", style="primary"))
    return InlineKeyboardMarkup(inline_keyboard=[row, [B(text="🎮 К играм", callback_data="games")]])


def tag(uid: int) -> str:
    return "🧪 <b>DEMO</b> · " if uid in ledger.demo_users else ""


def who(msg: Message, name: str | None) -> str:
    return f"👤 {html.escape(name)}\n" if name and msg.chat.type != "private" else ""


def bet_error(amt: int) -> str | None:
    lo, hi = settings.get_int("min_bet"), settings.get_int("max_bet")
    if amt < lo or amt > hi:
        return f"Ставка от {fmt(lo)} до {fmt(hi)} {config.CUR}"
    return None


async def _bal(uid: int) -> str:
    return fmt(await ledger.balance(uid))


# ───────────────────── меню в личке ─────────────────────
@router.callback_query(F.data.startswith("pick:"))
async def pick(c: CallbackQuery):
    await c.answer()
    game = c.data.split(":")[1]
    info = {"crash": "🚀 <b>Краш</b>: множитель растёт, заберите выигрыш до краха.",
            "dice": f"🎯 <b>Кости 50/50</b>: меньше или больше 50, выплата x{dice.payout_mult(edge_even()):.2f}.",
            "mines": "💣 <b>Мины</b>: открывайте клетки, множитель растёт с каждой."}[game]
    await c.message.edit_text(f"{tag(c.from_user.id)}{info}\nБаланс: {await _bal(c.from_user.id)} {config.CUR}\n\nВыберите ставку:",
                              reply_markup=bets_kb(game))


@router.callback_query(F.data.startswith("bet:"))
async def bet(c: CallbackQuery):
    _, game, amt = c.data.split(":")
    amt = int(amt)
    if err := bet_error(amt):
        return await c.answer(err, show_alert=True)
    if game == "dice":
        await c.answer()
        m = dice.payout_mult(edge_even())
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [B(text=f"⬇️ Меньше 50 · x{m:.2f}", callback_data=f"dice:{amt}:lt", style="primary"),
             B(text=f"⬆️ Больше 50 · x{m:.2f}", callback_data=f"dice:{amt}:gt", style="success")],
            [B(text="← Назад", callback_data="pick:dice")]])
        await c.message.edit_text(f"🎯 Ставка <b>{fmt(amt)} {config.CUR}</b>\nВыбери сторону:", reply_markup=kb)
    elif game == "mines":
        await c.answer()
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [B(text="💣 3 · спокойно", callback_data=f"mnstart:{amt}:3", style="success"),
             B(text="💣 5 · риск", callback_data=f"mnstart:{amt}:5", style="primary"),
             B(text="💣 10 · ад", callback_data=f"mnstart:{amt}:10", style="danger")],
            [B(text="← Назад", callback_data="pick:mines")]])
        await c.message.edit_text(f"💣 Ставка <b>{fmt(amt)} {config.CUR}</b>\nСколько мин на поле?", reply_markup=kb)
    elif game == "crash":
        if err := await start_crash(c.from_user.id, amt, c.message, edit=True):
            return await c.answer(err, show_alert=True)
        await c.answer()


# ───────────────────── Кости ─────────────────────
async def do_dice(uid: int, amt: int, side: str):
    """Возвращает (ошибка | None, текст результата)."""
    if err := bet_error(amt):
        return err, ""
    if not await ledger.debit(uid, amt, "bet", "dice"):
        return "Недостаточно средств", ""
    s, cl, n = await ledger.next_roll(uid)
    e = edge_even()
    r = dice.roll(s, cl, n)
    win = dice.is_win(side, r)
    payout = cap(int(amt * dice.payout_mult(e))) if win else 0
    if payout:
        await ledger.credit(uid, payout, "win", "dice")
    await ledger.log_round(uid, "dice", amt, payout, seed_hash(s), cl, n)
    res = f"✅ Выигрыш {fmt(payout)} {config.CUR}" if win else f"❌ Проигрыш {fmt(amt)} {config.CUR}"
    return None, f"{tag(uid)}🎲 Выпало: <b>{r:.2f}</b> ({'меньше' if side == 'lt' else 'больше'} 50)\n{res}\nБаланс: {await _bal(uid)} {config.CUR}"


@router.callback_query(F.data.startswith("dice:"))
async def play_dice(c: CallbackQuery):
    _, amt, side = c.data.split(":")
    err, text = await do_dice(c.from_user.id, int(amt), side)
    if err:
        return await c.answer(err, show_alert=True)
    await c.message.edit_text(text, reply_markup=again_kb_generic("dice", int(amt)))
    await c.answer()


# ───────────────────── Краш ─────────────────────
@dataclass
class CrashGame:
    uid: int
    bet: int
    cp: float
    seed_hash: str
    client_seed: str
    nonce: int
    name: str | None
    tick: float
    msg: Message | None = None
    t0: float = field(default_factory=time.monotonic)
    done: bool = False

    @property
    def private(self) -> bool:
        return self.msg.chat.type == "private"


def cash_kb(uid: int, payout: int | None = None):
    label = f"💸 Забрать {fmt(payout)} {config.CUR}" if payout else "💸 Забрать"
    return InlineKeyboardMarkup(inline_keyboard=[[B(text=label, callback_data=f"crash:cash:{uid}", style="success")]])


def _bar(m: float) -> str:
    import math
    filled = min(10, int(math.log(max(m, 1.0)) / math.log(30) * 10) + 1)
    return "▰" * filled + "▱" * (10 - filled)


def _run_text(bet: int, m: float) -> str:
    return (f"🚀 <b>x{m:.2f}</b>\n{_bar(m)}\n"
            f"Ставка {fmt(bet)} · сейчас <b>{fmt(int(bet * m))} {config.CUR}</b>")


def again_kb(g: CrashGame):
    return again_kb_generic("crash", g.bet) if g.private else None


def _crash_text(g: CrashGame, body: str) -> str:
    return f"{who(g.msg, g.name)}{tag(g.uid)}{body}"


async def start_crash(uid: int, amt: int, target: Message, edit: bool, name: str | None = None) -> str | None:
    if err := bet_error(amt):
        return err
    if uid in crash_games:
        return "Игра уже идёт"
    if not await ledger.debit(uid, amt, "bet", "crash"):
        return "Недостаточно средств"
    s, cl, n = await ledger.next_roll(uid)
    private = target.chat.type == "private"
    g = CrashGame(uid, amt, crash.crash_point(s, cl, n, edge()), seed_hash(s), cl, n, name, 1.0 if private else 3.0)
    crash_games[uid] = g
    text = _run_text(amt, 1.0)
    try:
        g.msg = await (target.edit_text if edit else target.answer)(
            f"{who(target, name)}{tag(uid)}{text}", reply_markup=cash_kb(uid, amt))
    except Exception:
        crash_games.pop(uid, None)
        await ledger.credit(uid, amt, "win", "crash_refund")     # сообщение не ушло: возвращаем ставку
        return "Не удалось начать игру, ставка возвращена"
    g.t0 = time.monotonic()
    asyncio.create_task(_crash_loop(g))
    return None


async def _finish_crash(g: CrashGame, payout: int):
    crash_games.pop(g.uid, None)
    if payout:
        await ledger.credit(g.uid, payout, "win", "crash")
    await ledger.log_round(g.uid, "crash", g.bet, payout, g.seed_hash, g.client_seed, g.nonce)


async def _crash_loop(g: CrashGame):
    while not g.done:
        await asyncio.sleep(g.tick)
        if g.done:
            return
        m = crash.mult_at(time.monotonic() - g.t0)
        if m >= g.cp:
            g.done = True
            await _finish_crash(g, 0)
            await g.msg.edit_text(_crash_text(g, f"💥 Краш на <b>x{g.cp:.2f}</b>\n❌ Проигрыш {fmt(g.bet)} {config.CUR}"),
                                  reply_markup=again_kb(g))
            return
        try:
            await g.msg.edit_text(_crash_text(g, _run_text(g.bet, m)),
                                  reply_markup=cash_kb(g.uid, int(g.bet * m)))
        except Exception:
            pass          # лимиты Telegram на правки: пропускаем кадр, расчёт идёт на сервере


@router.callback_query(F.data.regexp(r"^crash:cash:\d+$"))
async def crash_cash(c: CallbackQuery):
    owner = int(c.data.split(":")[2])
    if c.from_user.id != owner:
        return await c.answer("Это не ваша игра", show_alert=True)
    g: CrashGame | None = crash_games.get(owner)
    if not g or g.done:
        return await c.answer("Раунд завершён")
    m = crash.mult_at(time.monotonic() - g.t0)     # множитель считает сервер, не клиент
    g.done = True                                  # флаг до первого await: двойной клик невозможен
    if m >= g.cp:
        await _finish_crash(g, 0)
        await g.msg.edit_text(_crash_text(g, f"💥 Краш на <b>x{g.cp:.2f}</b>\n❌ Проигрыш {fmt(g.bet)} {config.CUR}"),
                              reply_markup=again_kb(g))
        return await c.answer()
    payout = cap(int(g.bet * m))
    await _finish_crash(g, payout)
    await g.msg.edit_text(_crash_text(g, f"✅ Забрали на <b>x{m:.2f}</b>\nВыигрыш {fmt(payout)} {config.CUR} "
                                         f"(краш был бы на x{g.cp:.2f})"), reply_markup=again_kb(g))
    await c.answer()


# ───────────────────── Мины ─────────────────────
def _mines_kb(uid: int, mines_n: int, opened: list[int], bet: int, boom: list[int] | None = None):
    rows = []
    for r in range(5):
        row = []
        for col in range(5):
            i = r * 5 + col
            if boom is not None:
                row.append(B(text="💣" if i in boom else ("💎" if i in opened else "▫️"), callback_data="noop"))
            else:
                row.append(B(text="💎" if i in opened else "⬜", callback_data=f"mn:{uid}:{i}"))
        rows.append(row)
    if boom is None and opened:
        pay = int(bet * mines.multiplier(mines_n, len(opened), edge()))
        rows.append([B(text=f"💸 Забрать {fmt(pay)} {config.CUR}", callback_data=f"mnc:{uid}", style="success")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def start_mines(uid: int, amt: int, n: int, target: Message, edit: bool, name: str | None = None) -> str | None:
    if err := bet_error(amt):
        return err
    if n not in (3, 5, 10):
        return "Мин может быть 3, 5 или 10"
    async with db.pool.acquire() as conn:
        if await conn.fetchval("SELECT 1 FROM mines_games WHERE user_id=$1", uid):
            return "Игра уже идёт"
    if not await ledger.debit(uid, amt, "bet", "mines"):
        return "Недостаточно средств"
    s, cl, nonce = await ledger.next_roll(uid)
    cells = mines.mine_cells(s, cl, nonce, n)
    async with db.pool.acquire() as conn:
        await conn.execute("INSERT INTO mines_games (user_id, bet, mines, mine_cells, seed_hash, client_seed, nonce)"
                           " VALUES ($1,$2,$3,$4,$5,$6,$7)", uid, amt, n, cells, seed_hash(s), cl, nonce)
    text = f"{who(target, name)}{tag(uid)}💣 Мины: {n} · ставка {fmt(amt)} {config.CUR}\nОткрывайте клетки:"
    kb = _mines_kb(uid, n, [], amt)
    await (target.edit_text if edit else target.answer)(text, reply_markup=kb)
    return None


@router.callback_query(F.data.startswith("mnstart:"))
async def mines_start_cb(c: CallbackQuery):
    _, amt, n = c.data.split(":")
    if err := await start_mines(c.from_user.id, int(amt), int(n), c.message, edit=True):
        return await c.answer(err, show_alert=True)
    await c.answer()


async def _mines_end(c: CallbackQuery, g, payout: int, boom: bool):
    uid = g["user_id"]
    await ledger.log_round(uid, "mines", g["bet"], payout, g["seed_hash"], g["client_seed"], g["nonce"])
    if payout:
        await ledger.credit(uid, payout, "win", "mines")
    head = "💥 Мина! ❌ Проигрыш" if boom else "✅ Выигрыш"
    amt = fmt(g["bet"]) if boom else fmt(payout)
    name = c.from_user.full_name
    await c.message.edit_text(f"{who(c.message, name)}{tag(uid)}{head} {amt} {config.CUR}",
                              reply_markup=_mines_kb(uid, g["mines"], list(g["opened"]), g["bet"], boom=list(g["mine_cells"])))
    if c.message.chat.type == "private":
        await c.message.answer("Сыграть ещё?", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            B(text="💣 Мины", callback_data="pick:mines"), B(text="← К играм", callback_data="games")]]))


@router.callback_query(F.data.regexp(r"^mn:\d+:\d+$"))
async def mines_open(c: CallbackQuery):
    _, owner, idx = c.data.split(":")
    owner, idx = int(owner), int(idx)
    if c.from_user.id != owner:
        return await c.answer("Это не ваша игра", show_alert=True)
    async with db.pool.acquire() as conn, conn.transaction():
        g = await conn.fetchrow("SELECT * FROM mines_games WHERE user_id=$1 FOR UPDATE", owner)
        if not g or idx in g["opened"]:
            return await c.answer()
        if idx in g["mine_cells"]:
            await conn.execute("DELETE FROM mines_games WHERE user_id=$1", owner)
            boom, payout = True, 0
        else:
            opened = list(g["opened"]) + [idx]
            if 25 - g["mines"] - len(opened) == 0:        # открыты все безопасные клетки
                await conn.execute("DELETE FROM mines_games WHERE user_id=$1", owner)
                boom, payout = False, cap(int(g["bet"] * mines.multiplier(g["mines"], len(opened), edge())))
                g = dict(g, opened=opened)
            else:
                await conn.execute("UPDATE mines_games SET opened=$1 WHERE user_id=$2", opened, owner)
                await c.message.edit_reply_markup(reply_markup=_mines_kb(owner, g["mines"], opened, g["bet"]))
                return await c.answer(f"x{mines.multiplier(g['mines'], len(opened), edge()):.2f}")
    await _mines_end(c, g, payout, boom)
    await c.answer()


@router.callback_query(F.data.regexp(r"^mnc:\d+$"))
async def mines_cash(c: CallbackQuery):
    owner = int(c.data.split(":")[1])
    if c.from_user.id != owner:
        return await c.answer("Это не ваша игра", show_alert=True)
    async with db.pool.acquire() as conn:
        g = await conn.fetchrow("DELETE FROM mines_games WHERE user_id=$1 AND cardinality(opened) > 0 RETURNING *", owner)
    if not g:                                     # DELETE ... RETURNING: двойной клик не выплатит дважды
        return await c.answer()
    payout = cap(int(g["bet"] * mines.multiplier(g["mines"], len(g["opened"]), edge())))
    await _mines_end(c, g, payout, boom=False)
    await c.answer()


@router.callback_query(F.data == "noop")
async def noop(c: CallbackQuery):
    await c.answer()
