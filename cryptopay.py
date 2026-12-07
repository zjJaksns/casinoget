"""Crypto Pay API (@CryptoBot). Только приём платежей: автовыплат (transfer) нет, выводы вручную."""
import aiohttp
from app.core import config, settings

BASE = "https://testnet-pay.crypt.bot/api" if config.CRYPTOPAY_TESTNET else "https://pay.crypt.bot/api"


async def _call(method: str, **params):
    async with aiohttp.ClientSession() as s:
        async with s.post(f"{BASE}/{method}", json=params,
                          headers={"Crypto-Pay-API-Token": config.CRYPTOPAY_TOKEN}) as r:
            data = await r.json()
    if not data.get("ok"):
        raise RuntimeError(f"CryptoPay {method}: {data}")
    return data["result"]


async def create_invoice(amount_micro: int):
    r = await _call("createInvoice", asset="USDT", amount=f"{amount_micro / float(settings.get("gram_rate")) / 1e6:.2f}",
                    description="Пополнение баланса", expires_in=3600)
    return str(r["invoice_id"]), r["bot_invoice_url"]


async def get_invoices(ids: list[str]):
    res = await _call("getInvoices", invoice_ids=",".join(ids))
    return {str(i["invoice_id"]): i["status"] for i in res["items"]}
