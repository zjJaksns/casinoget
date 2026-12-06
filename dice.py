from app.core.fair import rand_float

def roll(server, client, nonce) -> float:
    return int(rand_float(server, client, nonce) * 10000) / 100   # 0.00 .. 99.99

def payout_mult(edge: float, chance: float = 50.0) -> float:
    return (1 - edge) * 100 / chance

def is_win(side: str, r: float) -> bool:
    return r < 50 if side == "lt" else r >= 50
