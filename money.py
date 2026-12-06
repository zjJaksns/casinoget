"""Перевод сумм в gram по курсам (для выдачи баланса админом)."""
import re

MICRO = 1_000_000
GRAM_UNITS = {"", "g", "gram", "грам", "грамм", "грамов", "г"}
RUB_UNITS = {"р", "р.", "руб", "руб.", "рублей", "рубля", "₽", "rub", "rur"}
STAR_UNITS = {"⭐", "⭐️", "зв", "звезд", "звезды", "звёзд", "звезда", "stars", "star", "xtr"}


def parse_money(text: str, rub_per_gram: float, star_rate_micro: int):
    """'500 руб' / '50 ⭐' / '3' → (gram_micro, описание) или None."""
    m = re.match(r"^\s*(\d+(?:[.,]\d+)?)\s*(.*?)\s*$", text.lower())
    if not m:
        return None
    num = float(m.group(1).replace(",", "."))
    unit = m.group(2)
    if unit in GRAM_UNITS:
        gram, desc = round(num * MICRO), f"{num:g} gram"
    elif unit in RUB_UNITS:
        if rub_per_gram <= 0:
            return None
        gram, desc = round(num / rub_per_gram * MICRO), f"{num:g} ₽ (курс {rub_per_gram:g} ₽ за 1 gram)"
    elif unit in STAR_UNITS:
        gram, desc = round(num * star_rate_micro), f"{num:g} ⭐ (курс {star_rate_micro / MICRO:g} gram за ⭐)"
    else:
        return None
    return (gram, desc) if gram > 0 else None
