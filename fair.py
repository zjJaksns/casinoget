"""Provably fair: HMAC-SHA256(server_seed, "client_seed:nonce:cursor").
Игроку заранее показывается sha256(server_seed). После смены сида раскрывается
сам server_seed, и любой может перепроверить все прошлые раунды."""
import hashlib
import hmac
import secrets


def new_server_seed() -> str:
    return secrets.token_hex(32)


def seed_hash(server_seed: str) -> str:
    return hashlib.sha256(server_seed.encode()).hexdigest()


def rand_float(server_seed: str, client_seed: str, nonce: int, cursor: int = 0) -> float:
    d = hmac.new(server_seed.encode(), f"{client_seed}:{nonce}:{cursor}".encode(),
                 hashlib.sha256).digest()
    return int.from_bytes(d[:6], "big") / 2**48   # [0, 1)


def shuffled(n: int, server_seed: str, client_seed: str, nonce: int) -> list[int]:
    """Fisher-Yates на детерминированном потоке."""
    arr = list(range(n))
    cur = 0
    for i in range(n - 1, 0, -1):
        j = int(rand_float(server_seed, client_seed, nonce, cur) * (i + 1))
        cur += 1
        arr[i], arr[j] = arr[j], arr[i]
    return arr
