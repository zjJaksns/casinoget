"""Настройки, которые админ меняет на лету из панели (хранятся в БД)."""
from app.core import config, db

_cache = {
    "ref_bonus": str(config.REF_BONUS),
    "ref_bonus_premium": str(config.REF_BONUS_PREMIUM),
    "ref_pay_on": config.REF_PAY_ON,
    "min_withdraw": str(config.MIN_WITHDRAW),
    "min_deposit": str(config.MIN_DEPOSIT),
    "min_bet": str(config.MIN_BET),
    "max_bet": str(config.MAX_BET),
    "house_edge": str(config.HOUSE_EDGE),
    "wager_mult": str(config.WAGER_MULT),
    "mult_even": str(config.MULT_EVEN),
    "gram_rate": str(config.GRAM_RATE),
    "max_win": str(config.MAX_WIN),
    "star_rate": str(config.STAR_RATE),
    "rub_per_gram": str(config.RUB_PER_GRAM),
}


async def load() -> None:
    async with db.pool.acquire() as c:
        for r in await c.fetch("SELECT key, value FROM settings"):
            _cache[r["key"]] = r["value"]


def get(key: str) -> str:
    return _cache[key]


def get_int(key: str) -> int:
    return int(_cache[key])


async def set_value(key: str, value) -> None:
    async with db.pool.acquire() as c:
        await c.execute("INSERT INTO settings (key, value) VALUES ($1,$2) "
                        "ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value", key, str(value))
    _cache[key] = str(value)
