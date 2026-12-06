from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery

from app.core import config, db, ledger
from app.core.config import fmt

router = Router()


class Promo(StatesGroup):
    code = State()


async def redeem(uid: int, code: str) -> str:
    code = code.strip().upper()
    async with db.pool.acquire() as c, c.transaction():
        p = await c.fetchrow("SELECT * FROM promos WHERE code=$1 FOR UPDATE", code)
        if not p or p["used"] >= p["max_uses"]:
            return "❌ Промокод не найден или закончился."
        ins = await c.fetchval("INSERT INTO promo_uses (code, user_id) VALUES ($1,$2) "
                               "ON CONFLICT DO NOTHING RETURNING 1", code, uid)
        if not ins:
            return "❌ Вы уже активировали этот промокод."
        await c.execute("UPDATE promos SET used = used + 1 WHERE code=$1", code)
        await ledger.credit(uid, p["amount"], "promo", code, conn=c)
    return f"✅ Промокод активирован: +{fmt(p['amount'])} {config.CUR}"


async def ask(m: Message, state: FSMContext):
    await state.set_state(Promo.code)
    await m.answer("🎁 Введите промокод (или /cancel):")


@router.message(F.text == "🎁 Промокод")
async def promo_btn(m: Message, state: FSMContext):
    await ask(m, state)


@router.callback_query(F.data == "promo")
async def promo_cb(c: CallbackQuery, state: FSMContext):
    await ask(c.message, state)
    await c.answer()


@router.message(StateFilter(Promo.code))
async def promo_code(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(await redeem(m.from_user.id, m.text or ""))
