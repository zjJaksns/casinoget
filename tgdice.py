"""Футбол и куб на анимированных эмодзи Telegram (sendDice): результат определяет сервер Telegram,
ни бот, ни оператор на него повлиять не могут.
Значения для футбола по документации библиотек: 1-3 мимо, 4-5 гол (Telegram это официально не гарантирует).
Если Telegram поменяет поведение — поправь FOOTBALL_GOAL, коэффициенты пересчитаются сами."""

FOOTBALL_GOAL = {4, 5}
FOOTBALL_N = 5

CUBE_SETS = {"lt": {1, 2, 3}, "gt": {4, 5, 6}, "even": {2, 4, 6}, "odd": {1, 3, 5},
             **{f"n{i}": {i} for i in range(1, 7)}}


def football_prob(side: str) -> float:
    goal = len(FOOTBALL_GOAL) / FOOTBALL_N
    return goal if side == "goal" else 1 - goal


def football_win(side: str, value: int) -> bool:
    return (value in FOOTBALL_GOAL) == (side == "goal")


def football_mult(side: str, edge: float) -> float:
    return (1 - edge) / football_prob(side)


def valid_cube(opt: str) -> bool:
    return opt in CUBE_SETS


def cube_win(opt: str, value: int) -> bool:
    return value in CUBE_SETS[opt]


def cube_mult(opt: str, edge: float) -> float:
    return (1 - edge) / (len(CUBE_SETS[opt]) / 6)
