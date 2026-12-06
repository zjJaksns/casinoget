import random
from app.core import fair
from app.games import crash, mines, dice

EDGE = 0.03


def test_deterministic():
    assert fair.rand_float("s", "c", 1) == fair.rand_float("s", "c", 1)
    assert fair.rand_float("s", "c", 1) != fair.rand_float("s", "c", 2)


def test_shuffle_is_permutation():
    assert sorted(fair.shuffled(25, "s", "c", 7)) == list(range(25))


def test_mines_unique_cells():
    cells = mines.mine_cells("s", "c", 3, 10)
    assert len(set(cells)) == 10 and all(0 <= x < 25 for x in cells)


def test_dice_rtp():
    n, bet, ret = 20000, 1.0, 0.0
    for i in range(n):
        if dice.is_win("lt", dice.roll("seed", "c", i)):
            ret += dice.payout_mult(EDGE)
    assert abs(ret / n - (1 - EDGE)) < 0.03


def test_crash_rtp_target_2x():
    n, wins = 40000, 0
    for i in range(n):
        if crash.crash_point("seed", "c", i, EDGE) >= 2.0:
            wins += 1
    assert abs(2.0 * wins / n - (1 - EDGE)) < 0.04


def test_mines_rtp_exact():
    # вероятность пережить k открытий * множитель = 1 - edge
    from math import comb
    for m in (3, 5, 10):
        for k in range(1, 25 - m):
            p = comb(25 - m, k) / comb(25, k)
            assert abs(p * mines.multiplier(m, k, EDGE) - (1 - EDGE)) < 1e-9


def test_football_and_cube_rtp_exact():
    from app.games import tgdice
    for side in ("goal", "miss"):
        p = tgdice.football_prob(side)
        assert abs(p * tgdice.football_mult(side, EDGE) - (1 - EDGE)) < 1e-9
    for opt in tgdice.CUBE_SETS:
        p = len(tgdice.CUBE_SETS[opt]) / 6
        assert abs(p * tgdice.cube_mult(opt, EDGE) - (1 - EDGE)) < 1e-9


def test_money_parse():
    from app.core.money import parse_money
    assert parse_money("500 руб", 90, 12000)[0] == round(500 / 90 * 1_000_000)
    assert parse_money("50 ⭐", 90, 12000)[0] == 600000
    assert parse_money("3", 90, 12000)[0] == 3_000_000
    assert parse_money("abc", 90, 12000) is None
    assert parse_money("5 бананов", 90, 12000) is None
