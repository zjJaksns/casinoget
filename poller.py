"""Раз в 15 сек проверяет неоплаченные счета CryptoBot и xRocket. Зачисление идемпотентно."""
import asyncio
import logging
from app.core import config, db, ledger
from app.core.config import fmt
from app.payments import cryptopay, xrocket

log = logging.getLogger(__name__)


async def run(bot):
    while True:
        try:
            await _tick(bot)
        except Exception:
            log.exception("poller error")
        await asyncio.sleep(15)


async def _set(dep_id: int, status: str):
    async with db.pool.acquire() as c:
        await c.execute("UPDATE deposits SET status=$1 WHERE id=$2 AND status='pending'", status, dep_id)


async def _paid(bot, dep_id: int):
    dep = await ledger.finalize_deposit(dep_id)
    if dep:
        await bot.send_message(dep["user_id"], f"✅ Зачислено {fmt(dep['amount'])} {config.CUR}")


async def _tick(bot):
    async with db.pool.acquire() as c:
        pend = await c.fetch("SELECT id, provider, invoice_id FROM deposits "
                             "WHERE status='pending' AND provider IN ('cryptobot','xrocket') LIMIT 100")
    crypto = [r for r in pend if r["provider"] == "cryptobot"]
    if crypto and config.CRYPTOPAY_TOKEN:
        statuses = await cryptopay.get_invoices([r["invoice_id"] for r in crypto])
        for r in crypto:
            st = statuses.get(r["invoice_id"])
            if st == "paid":
                await _paid(bot, r["id"])
            elif st == "expired":
                await _set(r["id"], "expired")
    if config.XROCKET_TOKEN:
        for r in (x for x in pend if x["provider"] == "xrocket"):
            st = await xrocket.get_status(r["invoice_id"])
            if st == "paid":
                await _paid(bot, r["id"])
            elif st == "expired":
                await _set(r["id"], "expired")
