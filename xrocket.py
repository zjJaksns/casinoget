"""xRocket Pay. Токен в виде JWT (eyJ...) = новый Current API (Bearer, https://pay.api.xrocket.exchange).
Токен без eyJ = старый API (заголовок Rocket-Pay-Key, https://pay.xrocket.tg).
Док: https://docs.xrocket.exchange/api/pay/pay-api-overview"""
import secrets

import aiohttp

from app.core import config, settings

PAID = {"paid", "completed", "success", "succeeded", "finalized", "confirmed"}
EXPIRED = {"expired", "cancelled", "canceled", "failed", "deleted"}


def _current() -> bool:
    return config.XROCKET_TOKEN.startswith("eyJ")


def _base() -> str:
    return config.XROCKET_URL or ("https://pay.api.xrocket.exchange" if _current() else "https://pay.xrocket.tg")


async def _req(method: str, path: str, json=None, params=None):
    headers = ({"Authorization": f"Bearer {config.XROCKET_TOKEN}"} if _current()
               else {"Rocket-Pay-Key": config.XROCKET_TOKEN})
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s:
        async with s.request(method, _base() + path, json=json, params=params, headers=headers) as r:
            try:
                data = await r.json(content_type=None)
            except Exception:
                data = {}
            if r.status >= 400:
                raise RuntimeError(f"xRocket {path}: HTTP {r.status} {str(data)[:200]}")
    return data


async def create_invoice(amount_micro: int):
    """Возвращает (invoice_id для опроса, ссылка на оплату). Сумма в gram переводится в USDT по GRAM_RATE."""
    usdt = f"{amount_micro / float(settings.get("gram_rate")) / 1e6:.2f}"
    if _current():
        cid = "lg" + secrets.token_hex(8)
        d = await _req("POST", "/api/v1/invoices", json={
            "price_currency": "USDT", "price_amount": usdt,
            "client_invoice_id": cid, "expires_in": 3_600_000})      # expires_in в миллисекундах
        d = d.get("data", d)
        links = d.get("links") or {}
        url = next((v for v in links.values() if isinstance(v, str) and v.startswith("http")), None) or d.get("link")
        if not url:
            raise RuntimeError(f"xRocket: нет ссылки в ответе: {str(d)[:200]}")
        return cid, url                       # дальше ищем счёт по client_invoice_id
    d = (await _req("POST", "/tg-invoices", json={
        "amount": float(usdt), "minPayment": 0, "numPayments": 1,
        "currency": "USDT", "description": "Пополнение баланса", "expiredIn": 3600}))["data"]
    return str(d["id"]), d["link"]


async def get_status(invoice_id: str) -> str:
    """Возвращает 'paid' | 'expired' | исходный статус."""
    if _current():
        d = await _req("GET", "/api/v1/invoice", params={"client_invoice_id": invoice_id})
        d = d.get("data", d)
    else:
        d = (await _req("GET", f"/tg-invoices/{invoice_id}"))["data"]
    st = str(d.get("status", "")).lower()
    if st in PAID:
        return "paid"
    if st in EXPIRED:
        return "expired"
    return st
