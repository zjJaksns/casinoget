import os

BOT_TOKEN = os.environ["BOT_TOKEN"]
DATABASE_URL = os.environ["DATABASE_URL"]
CRYPTOPAY_TOKEN = os.getenv("CRYPTOPAY_TOKEN", "")
CRYPTOPAY_TESTNET = os.getenv("CRYPTOPAY_TESTNET", "1") == "1"
import re
ADMIN_IDS = {int(x) for x in re.findall(r"\d+", os.getenv("ADMIN_IDS", ""))}
HOUSE_EDGE = float(os.getenv("HOUSE_EDGE", "0.05"))
MULT_EVEN = float(os.getenv("MULT_EVEN", "1.6"))     # икс в играх 50/50: куб, кости, футбол
WAGER_MULT = float(os.getenv("WAGER_MULT", "1.7"))   # отыгрыш пополнений и бонусов перед выводом
REF_BONUS = int(float(os.getenv("REF_BONUS", "0.07")) * 1_000_000)               # за обычного реферала
REF_BONUS_PREMIUM = int(float(os.getenv("REF_BONUS_PREMIUM", "0.10")) * 1_000_000)  # за реферала с TG Premium
REF_PAY_ON = os.getenv("REF_PAY_ON", "start")  # start = сразу при старте друга, deposit = после его 1-го депозита
XROCKET_TOKEN = os.getenv("XROCKET_TOKEN", "")
XROCKET_URL = os.getenv("XROCKET_URL", "")        # пусто = авто: JWT-токен (eyJ...) → новый API, иначе старый
STAR_RATE = int(float(os.getenv("STAR_RATE", "0.012")) * 1_000_000)   # gram за 1 ⭐ Telegram Stars
RUB_PER_GRAM = float(os.getenv("RUB_PER_GRAM", "90"))                  # рублей за 1 gram (пополнение через поддержку)
MIN_STARS = int(os.getenv("MIN_STARS", "10"))
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "").lstrip("@")
LAVEPAY_API_KEY = os.getenv("LAVEPAY_API_KEY", "")   # ключ мерчанта лавэшки (LAVE-...)
LAVESHKA_INFO = os.getenv("LAVESHKA_INFO", "Реквизиты не заданы (LAVESHKA_INFO в .env)").replace("\\n", "\n")

CUR = os.getenv("CURRENCY", "gram")                 # название внутренней валюты
GRAM_RATE = float(os.getenv("GRAM_RATE", "1"))      # сколько gram дают за 1 USDT при пополнении
MICRO = 1_000_000          # 1 gram = 1_000_000 микро-единиц (всё считаем целыми)
MIN_DEPOSIT = int(float(os.getenv("MIN_DEPOSIT", "0.1")) * MICRO)
MIN_WITHDRAW = int(float(os.getenv("MIN_WITHDRAW", "2")) * MICRO)     # мин. вывод: 2 gram
MIN_BET = int(float(os.getenv("MIN_BET", "0.1")) * MICRO)
MAX_WIN = int(float(os.getenv("MAX_WIN", "1000")) * MICRO)          # потолок выигрыша за одну ставку
DEFAULT_BET = int(float(os.getenv("DEFAULT_BET", "1")) * MICRO)
MAX_BET = int(float(os.getenv("MAX_BET", "100")) * MICRO)
BET_PRESETS = [100_000, 500_000, 1_000_000, 5_000_000, 10_000_000, 25_000_000]


def fmt(m: int) -> str:
    return f"{m / MICRO:.2f}"


def to_micro(text: str) -> int | None:
    try:
        v = round(float(text.replace(",", ".")) * MICRO)
    except ValueError:
        return None
    return v if v > 0 else None
