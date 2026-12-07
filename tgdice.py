"""Игры на анимированных эмодзи Telegram (sendDice): исход определяет сервер Telegram,
ни бот, ни оператор на него повлиять не могут. Значения подтверждены документацией библиотек и замерами сообщества:
⚽ 1-5 (4-5 гол) · 🏀 1-5 (4-5 попал) · 🎲 🎳 🎯 1-6 (🎳 6 страйк, 🎯 6 яблочко) · 🎰 1-64 (тройки: 1, 22, 43, 64).
Telegram эти значения официально не гарантирует: если изменит, поправь GOAL_VALUES, коэффициенты пересчитаются сами."""

EMOJI = {"football": "⚽", "basket": "🏀", "cube": "🎲", "bowling": "🎳", "darts": "🎯", "slots": "🎰"}
N_VALUES = {"football": 5, "basket": 5, "cube": 6, "bowling": 6, "darts": 6, "slots": 64}
GOAL_VALUES = {4, 5}                      # ⚽ и 🏀: попадание
FOOTBALL_GOAL = GOAL_VALUES               # совместимость
FOOTBALL_N = 5

CUBE_SETS = {"lt": {1, 2, 3}, "gt": {4, 5, 6}, "even": {2, 4, 6}, "odd": {1, 3, 5},
             **{f"n{i}": {i} for i in range(1, 7)}}


def outcome_set(game: str, choice: str) -> set[int]:
    if game in ("football", "basket"):
        return set(GOAL_VALUES) if choice == "goal" else set(range(1, 6)) - GOAL_VALUES
    return CUBE_SETS[choice]


def valid_choice(game: str, choice: str) -> bool:
    if game in ("football", "basket"):
        return choice in ("goal", "miss")
    if game == "slots":
        return choice == "spin"
    return choice in CUBE_SETS


def prob(game: str, choice: str) -> float:
    return len(outcome_set(game, choice)) / N_VALUES[game]


def win(game: str, choice: str, value: int) -> bool:
    return value in outcome_set(game, choice)


def mult(game: str, choice: str, edge: float) -> float:
    return (1 - edge) / prob(game, choice)


# ── совместимость со старым кодом ──
def football_prob(side): return prob("football", side)
def football_win(side, value): return win("football", side, value)
def football_mult(side, edge): return mult("football", side, edge)
def valid_cube(opt): return opt in CUBE_SETS
def cube_win(opt, value): return win("cube", opt, value)
def cube_mult(opt, edge): return mult("cube", opt, edge)


# ── 🎰 слоты: значение 1-64 = три барабана по основанию 4 ──
SLOT_SYMBOLS = ["BAR", "🍇", "🍋", "7️⃣"]
TRIPLE_MULT = {3: 25, 0: 8, 1: 5, 2: 5}      # 777 / BAR / виноград / лимон
TWO_SEVENS_MULT = 1                          # две семёрки: возврат ставки


def slot_reels(value: int) -> tuple[int, int, int]:
    n = value - 1
    return n % 4, (n // 4) % 4, n // 16


def slots_mult(value: int) -> int:
    a, b, c = slot_reels(value)
    if a == b == c:
        return TRIPLE_MULT[a]
    if [a, b, c].count(3) == 2:
        return TWO_SEVENS_MULT
    return 0


def slots_rtp() -> float:
    return sum(slots_mult(v) for v in range(1, 65)) / 64


def slots_text(value: int) -> str:
    return " ".join(SLOT_SYMBOLS[i] for i in slot_reels(value))
