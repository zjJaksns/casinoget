"""Lave Pay (@laveshka). Официальная библиотека: pip install lavepay (ключ LAVEPAY_API_KEY, LAVE-...).
Счёт создаётся с order_id, оплату ловит опрос (start_polling). Если событие пропущено (рестарт бота) —
админ зачисляет вручную из /admin → Заявки."""
import logging
from decimal import Decimal

from app.core import config, db, ledger, settings
from app.core.config import fmt

log = logging.getLogger(__name__)
_lp = None


def enabled() -> bool:
    return bool(config.LAVEPAY_API_KEY)


def _client():
    global _lp
    if _lp is None:
        from lavepay import LavePay          # импорт здесь, чтобы бот стартовал даже без пакета
        _lp = LavePay(config.LAVEPAY_API_KEY)
    return _lp


def _usd(amount_micro: int) -> str:
    return f"{amount_micro / float(settings.get("gram_rate")) / 1e6:.2f}"


async def create_invoice(amount_micro: int, order_id: str) -> str:
    inv = await _client().invoices.create(Decimal(_usd(amount_micro)), order_id=order_id,
                                          description="Пополнение баланса")
    return inv.pay_url


async def start(bot) -> None:
    if not enabled():
        return
    try:
        lp = _client()

        @lp.invoice_paid()
        async def _paid(invoice):
            async with db.pool.acquire() as c:
                rows = await c.fetch("SELECT id, invoice_id, amount FROM deposits "
                                     "WHERE provider='laveshka' AND status='pending'")
            for r in rows:
                if invoice.matches(amount=_usd(r["amount"]), order_id=r["invoice_id"]):   # сверяем сумму и заказ
                    dep = await ledger.finalize_deposit(r["id"])
                    if dep:
                        await bot.send_message(dep["user_id"], f"✅ Зачислено {fmt(dep['amount'])} {config.CUR}")
                    break

        await lp.start_polling(discover=True)
    except Exception:
        log.exception("Lave Pay: опрос остановлен (пополнения через лавэшку — вручную из /admin → Заявки)")
