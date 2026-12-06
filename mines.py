from math import comb
from app.core.fair import shuffled

SIZE = 25

def mine_cells(server, client, nonce, mines: int) -> list[int]:
    return sorted(shuffled(SIZE, server, client, nonce)[:mines])

def multiplier(mines: int, opened: int, edge: float) -> float:
    if opened == 0:
        return 1.0
    return (1 - edge) * comb(SIZE, opened) / comb(SIZE - mines, opened)
