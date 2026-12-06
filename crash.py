import math
from app.core.fair import rand_float

GROWTH = 0.075      # m(t) = e^(GROWTH * t)
MAX_MULT = 1000.0

def crash_point(server, client, nonce, edge: float) -> float:
    r = rand_float(server, client, nonce)
    if r < edge:                       # мгновенный краш = комиссия казино
        return 1.00
    return min(MAX_MULT, math.floor(100 * (1 - edge) / (1 - r)) / 100)

def mult_at(t: float) -> float:
    return math.floor(100 * math.exp(GROWTH * t)) / 100
