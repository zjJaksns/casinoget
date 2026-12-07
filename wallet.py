from aiogram import Router, F, Bot
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton as B,
                           LabeledPrice, PreCheckoutQuery)

from app.core import config, db, ledger, settings
from app.core.config import fmt, to_micro
from app.payments import cryptopay, lave, xrocket
import html
import logging
import secrets

router = Router()
log = logging.getLogger(__name__)


class Wallet(StatesGroup):
    amount = State()
    wd = State()
    proof = State()


def _admin_kb(prefix: str, dep_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[[
        B(text="✅ Подтвердить", callback_data=f"{prefix}ok:{dep_id}"),
        B(text="❌ Отклонить", callback_data=f"{prefix}no:{dep_id}")]])


# ───────── Пополнение: выбор способа ─────────
async def _dep_menu(msg: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [B(text="⭐ Telegram Stars", callback_data="dep:stars", style="primary"),
         B(text="🟠 Лавэшка", callback_data="dep:laveshka", style="success")],
        [B(text="🚀 xRocket", callback_data="dep:xrocket"), B(text="💎 CryptoBot", callback_data="dep:cryptobot")],
        [B(text="₽ Рубли через поддержку", callback_data="dep:rub")]])
    await msg.answer("💰 Выберите способ пополнения:", reply_markup=kb)


async def _wager_block(uid: int) -> str | None:
    left = await ledger.wager_left(uid)
    if left > 0:
        return (f"Чтобы вывести, нужно отыграть пополнения и бонусы в x{float(settings.get('wager_mult')):g}.\n"
                f"Осталось сыграть ставками: <b>{fmt(left)} {config.CUR}</b>.")
    return None


async def _only_private(m: Message, bot: Bot) -> bool:
    if m.chat.type == "private":
        return False
    me = await bot.me()
    await m.answer(f"Пополнение и вывод — в личке: @{me.username}")
    return True


@router.callback_query(F.data == "dep")
async def dep_choose(c: CallbackQuery):
    await _dep_menu(c.message)
    await c.answer()


@router.message(Command("deposit"))
@router.message(F.text == "💰 Пополнить")
async def cmd_deposit(m: Message, bot: Bot):
    if not await _only_private(m, bot):
        await _dep_menu(m)


@router.message(Command("withdraw"))
@router.message(F.text == "💸 Вывести")
async def cmd_withdraw(m: Message, bot: Bot, state: FSMContext):
    if not await _only_private(m, bot):
        if msg := await _wager_block(m.from_user.id):
            return await m.answer(msg)
        await state.set_state(Wallet.wd)
        await m.answer(f"↑ Вывод. Введите сумму от {fmt(settings.get_int('min_withdraw'))} {config.CUR} (или /cancel).")


@router.callback_query(F.data.startswith("dep:"))
async def dep_method(c: CallbackQuery, state: FSMContext):
    method = c.data.split(":")[1]
    if method == "rub":                                   # рубли: платят админу, он выдаёт баланс из панели
        rate = float(settings.get("rub_per_gram"))
        text = (f"₽ <b>Пополнение рублями</b>\nКурс: 1 {config.CUR} = {rate:g} ₽\n\n"
                f"Напишите в поддержку, укажите свой ID <code>{c.from_user.id}</code> и сумму. "
                "После оплаты администратор пополнит баланс.")
        kb = (InlineKeyboardMarkup(inline_keyboard=[[B(text="Написать в поддержку", url=f"https://t.me/{config.SUPPORT_USERNAME}")]])
              if config.SUPPORT_USERNAME else None)
        await c.message.answer(text, reply_markup=kb)
        return await c.answer()
    await state.set_state(Wallet.amount)
    await state.update_data(method=method)
    if method == "stars":
        rate = settings.get_int("star_rate")
        await c.message.answer(f"⭐ Курс: 1 ⭐ = {rate / config.MICRO:g} {config.CUR}\n"
                               f"Введите количество звёзд (от {config.MIN_STARS}) или /cancel.")
    else:
        await c.message.answer(f"Введите сумму от {fmt(settings.get_int('min_deposit'))} {config.CUR} (или /cancel).")
    await c.answer()


@router.message(StateFilter(Wallet.amount))
async def dep_amount(m: Message, state: FSMContext):
    method = (await state.get_data())["method"]
    if method == "stars":
        return await _stars_invoice(m, state)
    amt = to_micro(m.text or "")
    if not amt or amt < settings.get_int('min_deposit'):
        return await m.answer(f"Минимум {fmt(settings.get_int('min_deposit'))} {config.CUR}, введите число.")
    uid = m.from_user.id

    if method in ("cryptobot", "xrocket"):
        token_ok = config.CRYPTOPAY_TOKEN if method == "cryptobot" else config.XROCKET_TOKEN
        if not token_ok:
            await state.clear()
            return await m.answer("Этот способ пока не подключён.")
        try:
            inv_id, url = await (cryptopay if method == "cryptobot" else xrocket).create_invoice(amt)
        except Exception:
            log.exception("create_invoice %s", method)
            await state.clear()
            return await m.answer("Не удалось создать счёт. Попробуйте другой способ или позже.")
        async with db.pool.acquire() as c:
            await c.execute("INSERT INTO deposits (provider, invoice_id, user_id, amount) VALUES ($1,$2,$3,$4)",
                            method, inv_id, uid, amt)
        await state.clear()
        return await m.answer(f"Счёт на {fmt(amt)} {config.CUR} (к оплате {amt / float(settings.get("gram_rate")) / 1e6:.2f} USDT). После оплаты баланс пополнится автоматически.",
                              reply_markup=InlineKeyboardMarkup(inline_keyboard=[[B(text="Оплатить", url=url)]]))

    if method == "laveshka" and lave.enabled():          # автоматически через API лавэшки
        order_id = "lg" + secrets.token_hex(6)
        async with db.pool.acquire() as c:
            dep_id = await c.fetchval("INSERT INTO deposits (provider, invoice_id, user_id, amount) "
                                      "VALUES ('laveshka',$1,$2,$3) RETURNING id", order_id, uid, amt)
        try:
            url = await lave.create_invoice(amt, order_id)
        except Exception:
            log.exception("lave create_invoice")
            async with db.pool.acquire() as c:
                await c.execute("UPDATE deposits SET status='failed' WHERE id=$1", dep_id)
            await state.clear()
            return await m.answer("Лавэшка сейчас недоступна. Попробуйте другой способ или позже.")
        await state.clear()
        return await m.answer(f"🟠 Счёт на {fmt(amt)} {config.CUR} (к оплате {amt / float(settings.get("gram_rate")) / 1e6:.2f} USD). "
                              "После оплаты баланс пополнится автоматически.",
                              reply_markup=InlineKeyboardMarkup(inline_keyboard=[[B(text="Оплатить в @laveshka", url=url)]]))

    # лавешка без API-ключа: ручное подтверждение
    async with db.pool.acquire() as c:
        dep_id = await c.fetchval(
            "INSERT INTO deposits (provider, invoice_id, user_id, amount, status) VALUES ('laveshka',$1,$2,$3,'new') RETURNING id",
            secrets.token_hex(6), uid, amt)
    await state.clear()
    await m.answer(f"🟠 <b>Пополнение через @laveshka</b>\nСумма: {fmt(amt)} {config.CUR}\n\n{html.escape(config.LAVESHKA_INFO)}\n\n"
                   "После перевода нажмите кнопку и отправьте скриншот/чек.",
                   reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                       B(text="✅ Я оплатил", callback_data=f"lvpaid:{dep_id}")]]))


@router.callback_query(F.data.startswith("lvpaid:"))
async def lv_paid(c: CallbackQuery, state: FSMContext):
    dep_id = int(c.data.split(":")[1])
    async with db.pool.acquire() as conn:
        ok = await conn.fetchval("SELECT 1 FROM deposits WHERE id=$1 AND user_id=$2 AND status='new'",
                                 dep_id, c.from_user.id)
    if not ok:
        return await c.answer("Заявка уже отправлена", show_alert=True)
    await state.set_state(Wallet.proof)
    await state.update_data(dep_id=dep_id)
    await c.message.answer("Отправьте скриншот или чек перевода одним сообщением.")
    await c.answer()


@router.message(StateFilter(Wallet.proof))
async def lv_proof(m: Message, state: FSMContext, bot: Bot):
    dep_id = (await state.get_data())["dep_id"]
    async with db.pool.acquire() as conn:
        dep = await conn.fetchrow("UPDATE deposits SET status='review' WHERE id=$1 AND status='new' RETURNING amount",
                                  dep_id)
    await state.clear()
    if not dep:
        return
    un = f"@{m.from_user.username}" if m.from_user.username else "—"
    for a in config.ADMIN_IDS:
        await m.forward(a)
        await bot.send_message(a, f"🟠 Лавешка #{dep_id}\nЮзер: {m.from_user.id} {un}\nСумма: {fmt(dep['amount'])} {config.CUR}",
                               reply_markup=_admin_kb("lv", dep_id))
    await m.answer("Заявка отправлена, ожидайте подтверждения.")


# ───────── Вывод: только заявка, выплачивает админ вручную ─────────
@router.callback_query(F.data == "wd")
async def wd_start(c: CallbackQuery, state: FSMContext):
    if msg := await _wager_block(c.from_user.id):
        await c.message.answer(msg)
        return await c.answer()
    await state.set_state(Wallet.wd)
    await c.message.answer(f"↑ Вывод. Введите сумму от {fmt(settings.get_int('min_withdraw'))} {config.CUR} (или /cancel).")
    await c.answer()


@router.message(StateFilter(Wallet.wd))
async def wd_amount(m: Message, state: FSMContext, bot: Bot):
    amt = to_micro(m.text or "")
    if not amt or amt < settings.get_int("min_withdraw"):
        return await m.answer(f"Минимум {fmt(settings.get_int('min_withdraw'))} {config.CUR}.")
    if msg := await _wager_block(m.from_user.id):
        await state.clear()
        return await m.answer(msg)
    if not await ledger.debit(m.from_user.id, amt, "withdraw_hold"):
        return await m.answer("Недостаточно средств.")
    async with db.pool.acquire() as c:
        wid = await c.fetchval("INSERT INTO withdrawals (user_id, amount) VALUES ($1,$2) RETURNING id",
                               m.from_user.id, amt)
    await state.clear()
    await m.answer(f"Заявка #{wid} на {fmt(amt)} {config.CUR} создана. Выплата вручную, ожидайте.")
    un = f"@{m.from_user.username}" if m.from_user.username else "без username"
    for a in config.ADMIN_IDS:
        await bot.send_message(a, f"↑ Вывод #{wid}\nЮзер: <code>{m.from_user.id}</code> {un}\nСумма: <b>{fmt(amt)} {config.CUR}</b>",
                               reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                                   B(text="✅ Выплачено", callback_data=f"wdok:{wid}"),
                                   B(text="❌ Отклонить", callback_data=f"wdno:{wid}")]]))


@router.callback_query(F.data == "myreqs")
async def my_reqs(c: CallbackQuery):
    icons = {"pending": "⏳", "new": "⏳", "review": "⏳", "paid": "✅", "rejected": "❌", "expired": "⌛"}
    async with db.pool.acquire() as conn:
        w = await conn.fetch("SELECT id, amount, status FROM withdrawals WHERE user_id=$1 ORDER BY id DESC LIMIT 10", c.from_user.id)
        d = await conn.fetch("SELECT id, amount, status, provider FROM deposits WHERE user_id=$1 ORDER BY id DESC LIMIT 10", c.from_user.id)
    lines = [f"{icons.get(r['status'], '•')} Вывод #{r['id']} · {fmt(r['amount'])} {config.CUR}" for r in w]
    lines += [f"{icons.get(r['status'], '•')} Пополнение {r['provider']} · {fmt(r['amount'])} {config.CUR}" for r in d]
    await c.message.answer("📄 <b>Мои заявки</b>\n" + ("\n".join(lines) or "Пока пусто"))
    await c.answer()


# ───────── Telegram Stars: счёт в XTR, зачисление по курсу на момент создания счёта ─────────
async def _stars_invoice(m: Message, state: FSMContext):
    txt = (m.text or "").strip()
    if not txt.isdigit() or not (config.MIN_STARS <= int(txt) <= 100_000):
        return await m.answer(f"Введите целое число звёзд от {config.MIN_STARS} до 100000.")
    stars = int(txt)
    gram = stars * settings.get_int("star_rate")
    if gram <= 0:
        await state.clear()
        return await m.answer("Пополнение звёздами сейчас недоступно.")
    await state.clear()
    await m.answer_invoice(
        title="Пополнение Liberal Gram", description=f"{stars} ⭐ → {fmt(gram)} {config.CUR}",
        payload=f"stars:{m.from_user.id}:{gram}", currency="XTR",
        prices=[LabeledPrice(label="Пополнение", amount=stars)])
