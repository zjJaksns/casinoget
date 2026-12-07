"""Кабинет (профиль, статистика, бонусы, партнёрка, настройки, помощь) и Касса."""
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton as B

from app.core import config, db, ledger, settings
from app.core.config import fmt
from app.bot.handlers import menu
from app.bot.state import crash_games
from app.bot.ui import ensure_user, show

router = Router()

PERIODS = {"day": ("за день", "1 day"), "week": ("за неделю", "7 days"),
           "month": ("за месяц", "30 days"), "all": ("за всё время", None)}


def _back(to: str = "cab", text: str = "← Кабинет"):
    return InlineKeyboardMarkup(inline_keyboard=[[B(text=text, callback_data=to)]])


# ───────── Кабинет ─────────
def cab_kb(uid: int) -> InlineKeyboardMarkup:
    rows = [[B(text="👤 Профиль", callback_data="cab:profile", style="primary"),
             B(text="🎁 Бонусы", callback_data="cab:bonus", style="success")],
            [B(text="🤝 Партнёрка", callback_data="cab:ref"), B(text="⚙️ Настройки", callback_data="cab:settings")],
            [B(text="🛟 Помощь", callback_data="cab:help"), B(text="📖 Правила", callback_data="rules")]]
    if uid in config.ADMIN_IDS:
        rows.append([B(text="🛠 Админ-панель", callback_data="adm:home", style="danger")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _cab_text(uid: int) -> str:
    bal = fmt(await ledger.balance(uid))
    return f"{menu.games_tag(uid)}👤 <b>Кабинет</b>\n\n💰 Баланс: <b>{bal} {config.CUR}</b>\n\nВыбери раздел 👇"


@router.message(F.text == "👤 Кабинет")
async def cab_msg(m: Message):
    await ensure_user(m.from_user)
    await show(m, await _cab_text(m.from_user.id), cab_kb(m.from_user.id))


@router.callback_query(F.data == "cab")
async def cab_cb(c: CallbackQuery):
    await c.answer()
    await show(c, await _cab_text(c.from_user.id), cab_kb(c.from_user.id))


@router.callback_query(F.data == "cab:profile")
async def cab_profile(c: CallbackQuery):
    await c.answer()
    await menu.profile(c.message, c.bot, c.from_user)


# ───────── Статистика ─────────
async def stats_text(uid: int, period: str) -> str:
    label, interval = PERIODS[period]
    cond = f"AND created_at >= now() - interval '{interval}'" if interval else ""
    async with db.pool.acquire() as c:
        r = await c.fetchrow(
            "SELECT count(*) n, COALESCE(sum(bet),0) bets, COALESCE(sum(payout),0) pay, "
            "count(*) FILTER (WHERE payout > bet) wins, count(*) FILTER (WHERE payout < bet) losses, "
            "COALESCE(sum(payout) FILTER (WHERE payout > bet),0) won, "
            "COALESCE(sum(bet) FILTER (WHERE payout < bet),0) lost "
            f"FROM rounds WHERE user_id=$1 {cond}", uid)
        dep = await c.fetchrow("SELECT count(*) n, COALESCE(sum(amount),0) s FROM deposits "
                               f"WHERE user_id=$1 AND status='paid' {cond}", uid)
        wd = await c.fetchrow("SELECT count(*) n, COALESCE(sum(amount),0) s FROM withdrawals "
                              f"WHERE user_id=$1 AND status='paid' {cond}", uid)
    cur = config.CUR
    return (f"📊 <b>Статистика {label}</b>\n\n"
            f"💰 Пополнено: <b>{fmt(dep['s'])} {cur}</b> ({dep['n']} раз)\n"
            f"💸 Выведено: <b>{fmt(wd['s'])} {cur}</b> ({wd['n']} раз)\n\n"
            f"🎮 Игр: <b>{r['n']}</b> на {fmt(r['bets'])} {cur}\n"
            f"🏆 Победы: {r['wins']} · выиграно {fmt(r['won'])} {cur}\n"
            f"🏳 Поражения: {r['losses']} · проиграно {fmt(r['lost'])} {cur}\n"
            f"📈 Итог по играм: <b>{(r['pay'] - r['bets']) / config.MICRO:+.2f} {cur}</b>")


@router.callback_query(F.data.regexp(r"^stats:(day|week|month|all)$"))
async def stats(c: CallbackQuery):
    await c.answer()
    period = c.data.split(":")[1]
    row = [B(text=("● " if k == period else "") + v[0].replace("за ", ""), callback_data=f"stats:{k}")
           for k, v in PERIODS.items()]
    kb = InlineKeyboardMarkup(inline_keyboard=[row, [B(text="← Кабинет", callback_data="cab")]])
    await show(c, await stats_text(c.from_user.id, period), kb)


# ───────── Бонусы, партнёрка ─────────
@router.callback_query(F.data == "cab:bonus")
async def bonus(c: CallbackQuery):
    await c.answer()
    left = await ledger.wager_left(c.from_user.id)
    text = ("🎁 <b>Бонусы</b>\n\n"
            "• Промокоды: вводи и получай gram на баланс.\n"
            f"• Партнёрка: {fmt(settings.get_int('ref_bonus'))} {config.CUR} за друга, "
            f"{fmt(settings.get_int('ref_bonus_premium'))} {config.CUR} за друга с Telegram Premium.\n"
            f"• Бонусы и пополнения нужно отыграть в x{float(settings.get('wager_mult')):g}.\n"
            + (f"\n🎯 Осталось отыграть: <b>{fmt(left)} {config.CUR}</b>" if left > 0 else "\n✅ Отыгрыш выполнен, вывод доступен"))
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [B(text="🎁 Ввести промокод", callback_data="promo", style="success")],
        [B(text="🤝 Партнёрка", callback_data="cab:ref"), B(text="🏆 Топ", callback_data="cab:top")],
        [B(text="← Кабинет", callback_data="cab")]])
    await show(c, text, kb)


@router.callback_query(F.data == "cab:ref")
async def ref(c: CallbackQuery):
    await c.answer()
    await menu.invite(c.message, c.bot, c.from_user)


@router.callback_query(F.data == "cab:top")
async def top(c: CallbackQuery):
    await c.answer()
    await menu.top(c.message)


# ───────── Настройки / помощь ─────────
async def _settings_view(uid: int):
    rows = [[B(text="🔐 Честность (provably fair)", callback_data="cab:fair")]]
    text = "⚙️ <b>Настройки</b>\n\nЗдесь проверка честности игр."
    if uid in config.ADMIN_IDS:
        on = uid in ledger.demo_users
        text += f"\n\n🧪 Демо-режим (только админы): <b>{'ВКЛ' if on else 'ВЫКЛ'}</b>. Игры идут на виртуальный баланс."
        rows.append([B(text=f"🧪 Демо: {'выключить' if on else 'включить'}", callback_data="cab:demo",
                       style="success" if not on else "danger")])
    rows.append([B(text="← Кабинет", callback_data="cab")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "cab:settings")
async def settings_screen(c: CallbackQuery):
    await c.answer()
    text, kb = await _settings_view(c.from_user.id)
    await show(c, text, kb)


@router.callback_query(F.data == "cab:demo")
async def toggle_demo(c: CallbackQuery):
    uid = c.from_user.id
    if uid not in config.ADMIN_IDS:
        return await c.answer("Недоступно", show_alert=True)
    async with db.pool.acquire() as conn:
        busy = await conn.fetchval("SELECT 1 FROM mines_games WHERE user_id=$1", uid)
    if busy or uid in crash_games:
        return await c.answer("Сначала закончи текущую игру", show_alert=True)
    await c.answer()
    await ledger.set_demo(uid, uid not in ledger.demo_users)
    text, kb = await _settings_view(uid)
    await show(c, text, kb)


@router.callback_query(F.data == "cab:fair")
async def fair(c: CallbackQuery):
    await c.answer()
    await menu.fairness(c.message, c.from_user)


@router.callback_query(F.data == "cab:help")
async def help_screen(c: CallbackQuery):
    await c.answer()
    text = ("🛟 <b>Помощь</b>\n\n"
            "• Пополнение: 💳 Касса → Пополнить (звёзды, крипта, лавэшка или рубли через поддержку).\n"
            "• Вывод: заявка из Кассы, выплачивает администратор вручную.\n"
            "• Играть можно и в чатах: напиши «куб», «футбол», «краш» или «слоты».\n"
            "• Вопросы по платежам: напиши в поддержку.")
    rows = []
    if config.SUPPORT_USERNAME:
        rows.append([B(text="✉️ Написать в поддержку", url=f"https://t.me/{config.SUPPORT_USERNAME}")])
    rows.append([B(text="← Кабинет", callback_data="cab")])
    await show(c, text, InlineKeyboardMarkup(inline_keyboard=rows))


# ───────── Касса ─────────
async def cashier_view(uid: int):
    bal = fmt(await ledger.balance(uid))
    left = await ledger.wager_left(uid)
    gr = float(settings.get("gram_rate"))
    sr = settings.get_int("star_rate") / config.MICRO
    rub = float(settings.get("rub_per_gram"))
    text = (f"{menu.games_tag(uid)}💳 <b>Касса</b>\n\n💰 Баланс: <b>{bal} {config.CUR}</b>\n\n"
            f"📈 <b>Курсы</b>\n• 1 USDT = {gr:g} {config.CUR}\n• 1 ⭐ = {sr:g} {config.CUR}\n• 1 {config.CUR} = {rub:g} ₽\n\n"
            f"⬇️ Пополнение от {fmt(settings.get_int('min_deposit'))} · ⬆️ Вывод от {fmt(settings.get_int('min_withdraw'))} {config.CUR}"
            + (f"\n🎯 До вывода осталось отыграть: <b>{fmt(left)} {config.CUR}</b>" if left > 0 else ""))
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [B(text="💰 Пополнить", callback_data="dep", style="success"), B(text="💸 Вывести", callback_data="wd", style="primary")],
        [B(text="📄 Мои заявки", callback_data="myreqs"), B(text="🎁 Промокод", callback_data="promo")]])
    return text, kb


@router.message(F.text == "💳 Касса")
async def cashier_msg(m: Message):
    await ensure_user(m.from_user)
    text, kb = await cashier_view(m.from_user.id)
    await show(m, text, kb)


@router.callback_query(F.data == "cashier")
async def cashier_cb(c: CallbackQuery):
    await c.answer()
    text, kb = await cashier_view(c.from_user.id)
    await show(c, text, kb)
