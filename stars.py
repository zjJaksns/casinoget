"""Приём оплаты Telegram Stars. Отдельный роутер, подключается первым: платёж не должен
попасть в чужое FSM-состояние и потеряться."""
import logging

from aiogram import Router, F
from aiogram.types import Message, PreCheckoutQuery

from app.core import config, db, ledger
from app.core.config import fmt

router = Router()
log = logging.getLogger(__name__)


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    ok = q.currency == "XTR" and q.invoice_payload.startswith(f"stars:{q.from_user.id}:")
    await q.answer(ok=ok, error_message=None if ok else "Платёж недействителен")


@router.message(F.successful_payment)
async def stars_paid(m: Message):
    sp = m.successful_payment
    try:
        _, uid, gram = sp.invoice_payload.split(":")
        uid, gram = int(uid), int(gram)
    except ValueError:
        return log.error("bad stars payload %r charge=%s", sp.invoice_payload, sp.telegram_payment_charge_id)
    if sp.currency != "XTR" or uid != m.from_user.id:
        return log.error("stars payload mismatch %r from=%s", sp.invoice_payload, m.from_user.id)
    async with db.pool.acquire() as c:        # charge_id уникален → повторная доставка не зачислит дважды
        dep_id = await c.fetchval("INSERT INTO deposits (provider, invoice_id, user_id, amount) "
                                  "VALUES ('stars',$1,$2,$3) ON CONFLICT DO NOTHING RETURNING id",
                                  sp.telegram_payment_charge_id, uid, gram)
    if dep_id and await ledger.finalize_deposit(dep_id):
        await m.answer(f"✅ Оплачено {sp.total_amount} ⭐ → зачислено {fmt(gram)} {config.CUR}")
