import html
import secrets

from aiogram import Router, F, Bot
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton as B

from app.core import config, db, ledger, settings
from app.core.config import fmt, to_micro
from app.core.money import parse_money
from app.bot.state import crash_games

router = Router()
router.message.filter(F.from_user.id.in_(config.ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(config.ADMIN_IDS))


class A(StatesGroup):
    value = State()      # ввод значения настройки (key в data)
    find = State()
    promo_new = State()
    promo_del = State()
    give_user = State()
    give_amount = State()


ADMIN_KB = InlineKeyboardMarkup(inline_keyboard=[
    [B(text="📊 Статистика", callback_data="adm:stats"), B(text="👤 Пользователь", callback_data="adm:user")],
    [B(text="💸 Выплаты", callback_data="adm:pay"), B(text="🎟 Промокоды", callback_data="adm:promo")],
    [B(text="📥 Заявки", callback_data="adm:reqs"), B(text="💰 Выдать баланс", callback_data="adm:give")]])


@router.message(Command("admin"))
async def admin(m: Message):
    await m.answer("🛠 <b>Админ-панель</b>", reply_markup=ADMIN_KB)


# ───────── Статистика ─────────
@router.callback_query(F.data == "adm:stats")
async def stats(c: CallbackQuery):
    async with db.pool.acquire() as conn:
        r = await conn.fetchrow("""SELECT
            (SELECT count(*) FROM users) users,
            (SELECT COALESCE(sum(amount),0) FROM deposits WHERE status='paid') dep,
            (SELECT COALESCE(sum(amount),0) FROM withdrawals WHERE status='paid') wd,
            (SELECT COALESCE(sum(amount),0) FROM withdrawals WHERE status='pending') wd_pending,
            (SELECT COALESCE(sum(bet),0) FROM rounds) bets,
            (SELECT COALESCE(sum(payout),0) FROM rounds) payouts,
            (SELECT COALESCE(sum(balance),0) FROM users) liability""")
    await c.message.answer(
        f"📊 <b>Статистика</b>\nПользователей: {r['users']}\nДепозиты: {fmt(r['dep'])}\n"
        f"Выплачено: {fmt(r['wd'])}\nВ очереди на вывод: {fmt(r['wd_pending'])}\n"
        f"Оборот: {fmt(r['bets'])}\nВыплаты игрокам: {fmt(r['payouts'])}\n"
        f"Доход казино (GGR): <b>{fmt(r['bets'] - r['payouts'])}</b>\nБалансы игроков (долг): {fmt(r['liability'])}")
    await c.answer()


# ───────── Настройки (всё меняется на лету, без перезапуска) ─────────
# key: (подпись, тип)  тип: micro = сумма в gram, percent = проценты
SETTINGS = {
    "ref_bonus": ("Реф. бонус", "micro"),
    "ref_bonus_premium": ("Реф. Premium", "micro"),
    "min_withdraw": ("Мин. вывод", "micro"),
    "min_deposit": ("Мин. пополнение", "micro"),
    "min_bet": ("Мин. ставка", "micro"),
    "max_bet": ("Макс. ставка", "micro"),
    "house_edge": ("Комиссия казино %", "percent"),
    "star_rate": ("Курс: gram за 1 ⭐", "micro"),
    "rub_per_gram": ("Курс: ₽ за 1 gram", "float"),
    "wager_mult": ("Отыгрыш перед выводом ×", "float"),
}


def _pay_text():
    mode = "сразу при старте друга" if settings.get("ref_pay_on") == "start" else "после 1-го депозита друга"
    lines = []
    for key, (label, kind) in SETTINGS.items():
        v = settings.get(key)
        if kind == "percent":
            lines.append(f"{label}: {float(v) * 100:.2f}%")
        elif kind == "float":
            lines.append(f"{label}: {float(v):g}")
        else:
            lines.append(f"{label}: {int(v) / config.MICRO:g} {config.CUR}")
    return "⚙️ <b>Настройки</b>\n" + "\n".join(lines) + f"\nНачисление рефов: {mode}"


def _pay_kb():
    btns = [B(text=label, callback_data=f"adm:set:{key}") for key, (label, _) in SETTINGS.items()]
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    rows.append([B(text="Режим начисления рефов", callback_data="adm:togglepay")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "adm:pay")
async def pay(c: CallbackQuery):
    await c.message.answer(_pay_text(), reply_markup=_pay_kb())
    await c.answer()


@router.callback_query(F.data == "adm:togglepay")
async def toggle_pay(c: CallbackQuery):
    await settings.set_value("ref_pay_on", "deposit" if settings.get("ref_pay_on") == "start" else "start")
    await c.message.edit_text(_pay_text(), reply_markup=_pay_kb())
    await c.answer("Готово")


@router.callback_query(F.data.startswith("adm:set:"))
async def set_ask(c: CallbackQuery, state: FSMContext):
    key = c.data.split(":")[2]
    await state.set_state(A.value)
    await state.update_data(key=key)
    kind = SETTINGS[key][1]
    hint = ("в процентах, например 3 (макс. 10)" if kind == "percent"
            else "числом, например 90" if kind == "float" else f"в {config.CUR}, например 0.07")
    await c.message.answer(f"{SETTINGS[key][0]}: введите новое значение {hint} (или /cancel):")
    await c.answer()


@router.message(StateFilter(A.value))
async def set_value(m: Message, state: FSMContext):
    try:
        num = float((m.text or "").strip().replace(",", "."))
    except ValueError:
        return await m.answer("Нужно число.")
    key = (await state.get_data())["key"]
    if num < 0:
        return await m.answer("Не может быть отрицательным.")
    if SETTINGS[key][1] == "percent":
        if num > 10:
            return await m.answer("Комиссия не может быть больше 10%.")
        val = num / 100
    elif SETTINGS[key][1] == "float":
        if num < 0 or (num == 0 and key != "wager_mult"):
            return await m.answer("Должно быть больше нуля (для отыгрыша 0 = выключить).")
        val = num
    else:
        val = round(num * config.MICRO)
    await settings.set_value(key, val)
    await state.clear()
    await m.answer("✅ Сохранено\n\n" + _pay_text(), reply_markup=_pay_kb())


# ───────── Демо-режим: тест игр без денег (только админы) ─────────
@router.message(Command("demo"))
async def demo(m: Message, command: CommandObject):
    uid = m.from_user.id
    u = m.from_user
    await ledger.get_or_create_user(uid, u.full_name, u.username, None, bool(u.is_premium))
    async with db.pool.acquire() as c:
        busy = await c.fetchval("SELECT 1 FROM mines_games WHERE user_id=$1", uid)
    if busy or uid in crash_games:
        return await m.answer("Сначала закончите текущую игру.")
    bal = None
    if command.args:
        try:
            bal = round(float(command.args.replace(",", ".")) * config.MICRO)
        except ValueError:
            return await m.answer("Пример: /demo 500 — включить демо с балансом 500")
        enable = True
    else:
        enable = uid not in ledger.demo_users
    new_bal = await ledger.set_demo(uid, enable, bal)
    if enable:
        await m.answer(f"🧪 <b>Демо-режим ВКЛ</b>. Игры идут на виртуальные {fmt(new_bal)} {config.CUR}, "
                       f"реальный баланс и статистика не затрагиваются.\n/demo 500 — задать баланс · /demo — выключить")
    else:
        await m.answer("Демо-режим выключен, игры снова на реальном балансе.")


# ───────── Просмотр пользователя ─────────
@router.callback_query(F.data == "adm:user")
async def user_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(A.find)
    await c.message.answer("Введите ID или @username (или /cancel):")
    await c.answer()


@router.message(StateFilter(A.find))
async def user_find(m: Message, state: FSMContext):
    q = (m.text or "").strip()
    async with db.pool.acquire() as c:
        if q.isdigit():
            u = await c.fetchrow("SELECT * FROM users WHERE id=$1", int(q))
        else:
            u = await c.fetchrow("SELECT * FROM users WHERE username=$1", q.lstrip("@").lower())
        if not u:
            return await m.answer("Не найден. Попробуйте ещё раз или /cancel.")
        uid = u["id"]
        refs = await c.fetchval("SELECT count(*) FROM users WHERE ref_by=$1", uid)
        dep = await c.fetchval("SELECT COALESCE(sum(amount),0) FROM deposits WHERE user_id=$1 AND status='paid'", uid)
        wd = await c.fetchval("SELECT COALESCE(sum(amount),0) FROM withdrawals WHERE user_id=$1 AND status='paid'", uid)
        turn = await c.fetchval("SELECT COALESCE(sum(bet),0) FROM rounds WHERE user_id=$1", uid)
        tx = await c.fetch("SELECT * FROM transactions WHERE user_id=$1 ORDER BY id DESC LIMIT 15", uid)
        rd = await c.fetch("SELECT * FROM rounds WHERE user_id=$1 ORDER BY id DESC LIMIT 10", uid)
    await state.clear()
    un = f"@{u['username']}" if u["username"] else "—"
    head = (f"👤 <b>{html.escape(u['name'] or '')}</b> {un}\nID: <code>{uid}</code> · Premium: {'да' if u['is_premium'] else 'нет'}\n"
            f"Баланс: <b>{fmt(u['balance'])}</b> · отыграть: {fmt(u['wager_left'])}\nПригласил: {u['ref_by'] or '—'} · рефералов: {refs}\n"
            f"Депозиты: {fmt(dep)} · Выводы: {fmt(wd)} · Оборот: {fmt(turn)}\n"
            f"Регистрация: {u['created_at']:%d.%m.%Y %H:%M}")
    tx_l = "\n".join(f"{t['created_at']:%d.%m %H:%M} {t['kind']} {'+' if t['amount'] > 0 else ''}{fmt(t['amount'])} {html.escape(t['meta'] or '')}"
                     for t in tx) or "—"
    rd_l = "\n".join(f"{r['created_at']:%d.%m %H:%M} {r['game']} ставка {fmt(r['bet'])} → {fmt(r['payout'])}" for r in rd) or "—"
    await m.answer(f"{head}\n\n<b>Транзакции:</b>\n<pre>{tx_l}</pre>\n<b>Раунды:</b>\n<pre>{rd_l}</pre>")


# ───────── Промокоды ─────────
async def _promo_text():
    async with db.pool.acquire() as c:
        rows = await c.fetch("SELECT * FROM promos ORDER BY created_at DESC LIMIT 20")
    lines = [f"<code>{r['code']}</code> · {fmt(r['amount'])} · {r['used']}/{r['max_uses']}" for r in rows]
    return "🎟 <b>Промокоды</b>\n" + ("\n".join(lines) or "Пока нет")


PROMO_KB = InlineKeyboardMarkup(inline_keyboard=[[
    B(text="➕ Создать", callback_data="adm:promo_new"), B(text="🗑 Удалить", callback_data="adm:promo_del")]])


@router.callback_query(F.data == "adm:promo")
async def promo(c: CallbackQuery):
    await c.message.answer(await _promo_text(), reply_markup=PROMO_KB)
    await c.answer()


@router.callback_query(F.data == "adm:promo_new")
async def promo_new_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(A.promo_new)
    await c.message.answer("Формат: <code>КОД сумма активаций</code>\nНапример: <code>LIBERAL 0.5 100</code>")
    await c.answer()


@router.message(StateFilter(A.promo_new))
async def promo_new(m: Message, state: FSMContext):
    parts = (m.text or "").split()
    amt = to_micro(parts[1]) if len(parts) == 3 else None
    if not amt or not parts[2].isdigit() or int(parts[2]) < 1:
        return await m.answer("Формат: КОД сумма активаций")
    code = parts[0].upper()
    async with db.pool.acquire() as c:
        ok = await c.fetchval("INSERT INTO promos (code, amount, max_uses) VALUES ($1,$2,$3) "
                              "ON CONFLICT DO NOTHING RETURNING 1", code, amt, int(parts[2]))
    await state.clear()
    await m.answer("✅ Создан" if ok else "Такой код уже есть")


@router.callback_query(F.data == "adm:promo_del")
async def promo_del_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(A.promo_del)
    await c.message.answer("Введите код для удаления:")
    await c.answer()


@router.message(StateFilter(A.promo_del))
async def promo_del(m: Message, state: FSMContext):
    async with db.pool.acquire() as c:
        r = await c.execute("DELETE FROM promos WHERE code=$1", (m.text or "").strip().upper())
    await state.clear()
    await m.answer("🗑 Удалён" if r.endswith("1") else "Не найден")


# ───────── Заявки ─────────
@router.callback_query(F.data == "adm:reqs")
async def reqs(c: CallbackQuery):
    async with db.pool.acquire() as conn:
        wd = await conn.fetch("SELECT w.id, w.amount, w.user_id, u.username FROM withdrawals w "
                              "JOIN users u ON u.id=w.user_id WHERE w.status='pending' ORDER BY w.id LIMIT 20")
        lv = await conn.fetch("SELECT d.id, d.amount, d.user_id, d.provider, u.username FROM deposits d "
                              "JOIN users u ON u.id=d.user_id WHERE d.status='review' OR "
                              "(d.status='pending' AND d.created_at < now() - interval '10 minutes') "
                              "ORDER BY d.id LIMIT 20")
    if not wd and not lv:
        await c.message.answer("Заявок нет")
    for r in wd:
        un = f"@{r['username']}" if r["username"] else ""
        await c.message.answer(f"↑ Вывод #{r['id']}\nЮзер: <code>{r['user_id']}</code> {un}\nСумма: <b>{fmt(r['amount'])} {config.CUR}</b>",
                               reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                                   B(text="✅ Выплачено", callback_data=f"wdok:{r['id']}"),
                                   B(text="❌ Отклонить", callback_data=f"wdno:{r['id']}")]]))
    for r in lv:
        un = f"@{r['username']}" if r["username"] else ""
        await c.message.answer(f"📥 Пополнение #{r['id']} ({r['provider']})\nЮзер: <code>{r['user_id']}</code> {un}\nСумма: {fmt(r['amount'])} {config.CUR}",
                               reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                                   B(text="✅ Подтвердить", callback_data=f"lvok:{r['id']}"),
                                   B(text="❌ Отклонить", callback_data=f"lvno:{r['id']}")]]))
    await c.answer()


@router.callback_query(F.data.startswith("wdok:"))
async def wd_ok(c: CallbackQuery, bot: Bot):
    wid = int(c.data.split(":")[1])
    async with db.pool.acquire() as conn:
        w = await conn.fetchrow("UPDATE withdrawals SET status='paid' WHERE id=$1 AND status='pending' "
                                "RETURNING user_id, amount", wid)
    if not w:
        return await c.answer("Уже обработано", show_alert=True)
    await bot.send_message(w["user_id"], f"✅ Выплата {fmt(w['amount'])} {config.CUR} отправлена.")
    await c.message.edit_text(f"Вывод #{wid}: выплачено ✅")
    await c.answer()


@router.callback_query(F.data.startswith("wdno:"))
async def wd_no(c: CallbackQuery, bot: Bot):
    wid = int(c.data.split(":")[1])
    async with db.pool.acquire() as conn:
        w = await conn.fetchrow("UPDATE withdrawals SET status='rejected' WHERE id=$1 AND status='pending' "
                                "RETURNING user_id, amount", wid)
    if not w:
        return await c.answer("Уже обработано", show_alert=True)
    await ledger.credit(w["user_id"], w["amount"], "withdraw_refund", str(wid))
    await bot.send_message(w["user_id"], f"Заявка #{wid} отклонена, средства возвращены на баланс.")
    await c.message.edit_text(f"Вывод #{wid}: отклонён ❌")
    await c.answer()


@router.callback_query(F.data.startswith("lvok:"))
async def lv_ok(c: CallbackQuery, bot: Bot):
    dep = await ledger.finalize_deposit(int(c.data.split(":")[1]), allowed=("review", "pending"))
    if not dep:
        return await c.answer("Уже обработано", show_alert=True)
    await bot.send_message(dep["user_id"], f"✅ Зачислено {fmt(dep['amount'])} {config.CUR}")
    await c.message.edit_text(f"Лавешка #{c.data.split(':')[1]}: зачислено ✅")
    await c.answer()


@router.callback_query(F.data.startswith("lvno:"))
async def lv_no(c: CallbackQuery, bot: Bot):
    did = int(c.data.split(":")[1])
    async with db.pool.acquire() as conn:
        d = await conn.fetchrow("UPDATE deposits SET status='rejected' WHERE id=$1 AND status IN ('review','pending') RETURNING user_id", did)
    if not d:
        return await c.answer("Уже обработано", show_alert=True)
    await bot.send_message(d["user_id"], "Пополнение через лавешку не подтверждено. Напишите в поддержку.")
    await c.message.edit_text(f"Лавешка #{did}: отклонено ❌")
    await c.answer()


# ───────── Выдать / списать баланс (рубли через поддержку, ручные пополнения) ─────────
async def _lookup(q: str):
    q = q.strip()
    async with db.pool.acquire() as c:
        if q.isdigit():
            return await c.fetchrow("SELECT id, name, username, balance FROM users WHERE id=$1", int(q))
        return await c.fetchrow("SELECT id, name, username, balance FROM users WHERE username=$1", q.lstrip("@").lower())


def _money(text: str):
    return parse_money(text, float(settings.get("rub_per_gram")), settings.get_int("star_rate"))


async def _give_preview(m: Message, state: FSMContext, action: str, user, text: str):
    parsed = _money(text)
    if not parsed:
        return await m.answer("Не понял сумму. Примеры: <code>500 руб</code>, <code>50 ⭐</code>, <code>3</code> (gram).")
    gram, desc = parsed
    await state.set_state(None)
    await state.update_data(action=action, target=user["id"], gram=gram, desc=desc)
    word = "Выдать" if action == "give" else "Списать"
    un = f"@{user['username']}" if user["username"] else ""
    await m.answer(f"{word} <b>{fmt(gram)} {config.CUR}</b> ← {desc}\nПользователь: {html.escape(user['name'] or '')} {un} "
                   f"(<code>{user['id']}</code>), баланс сейчас {fmt(user['balance'])}",
                   reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                       B(text="✅ Подтвердить", callback_data="give:ok"), B(text="❌ Отмена", callback_data="give:no")]]))


@router.callback_query(F.data == "adm:give")
async def give_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state(A.give_user)
    await state.update_data(action="give")
    await c.message.answer("Кому выдать? ID или @username (или /cancel).\nБыстро: <code>/give @user 500 руб</code> · "
                           "<code>/take @user 3</code>")
    await c.answer()


@router.message(StateFilter(A.give_user))
async def give_user(m: Message, state: FSMContext):
    u = await _lookup(m.text or "")
    if not u:
        return await m.answer("Не найден. Пользователь должен хотя бы раз запустить бота. Ещё раз или /cancel.")
    await state.update_data(target=u["id"])
    await state.set_state(A.give_amount)
    await m.answer(f"Сумма для {u['id']}: <code>500 руб</code>, <code>50 ⭐</code> или <code>3</code> (gram). "
                   f"Курс: {float(settings.get('rub_per_gram')):g} ₽ за 1 gram, 1 ⭐ = {settings.get_int('star_rate') / config.MICRO:g} gram.")


@router.message(StateFilter(A.give_amount))
async def give_amount(m: Message, state: FSMContext):
    data = await state.get_data()
    u = await _lookup(str(data["target"]))
    await _give_preview(m, state, data.get("action", "give"), u, m.text or "")


@router.message(Command("give", "take"))
async def give_cmd(m: Message, command: CommandObject, state: FSMContext):
    parts = (command.args or "").split(maxsplit=1)
    if len(parts) < 2:
        return await m.answer(f"Пример: /{command.command} @user 500 руб")
    u = await _lookup(parts[0])
    if not u:
        return await m.answer("Пользователь не найден.")
    await _give_preview(m, state, command.command, u, parts[1])


@router.callback_query(F.data == "give:no")
async def give_no(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.edit_text("Отменено.")
    await c.answer()


@router.callback_query(F.data == "give:ok")
async def give_ok(c: CallbackQuery, state: FSMContext, bot: Bot):
    d = await state.get_data()
    await state.clear()
    if not d.get("gram"):
        return await c.answer("Устарело, начните заново", show_alert=True)
    uid, gram, admin = d["target"], d["gram"], c.from_user.id
    if d["action"] == "give":
        async with db.pool.acquire() as conn:
            dep_id = await conn.fetchval("INSERT INTO deposits (provider, invoice_id, user_id, amount) "
                                         "VALUES ('manual',$1,$2,$3) RETURNING id",
                                         f"adm{admin}-{secrets.token_hex(4)}", uid, gram)
        dep = await ledger.finalize_deposit(dep_id)
        if not dep:
            return await c.message.edit_text("Ошибка зачисления.")
        await bot.send_message(uid, f"✅ Баланс пополнен на {fmt(gram)} {config.CUR}")
        await c.message.edit_text(f"✅ Выдано {fmt(gram)} {config.CUR} пользователю {uid} ({d['desc']})")
    else:
        if not await ledger.debit(uid, gram, "admin_debit", f"by {admin}: {d['desc']}"):
            return await c.message.edit_text("У пользователя недостаточно средств.")
        await c.message.edit_text(f"✅ Списано {fmt(gram)} {config.CUR} у {uid}")
    await c.answer()
