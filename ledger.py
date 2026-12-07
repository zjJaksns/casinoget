"""Все деньги проходят здесь. Списание атомарное: UPDATE ... WHERE balance >= x."""
import secrets
from app.core import config, db, settings
from app.core.fair import new_server_seed, seed_hash


def ref_bonus(is_premium: bool) -> int:
    return settings.get_int('ref_bonus_premium' if is_premium else 'ref_bonus')


async def get_or_create_user(uid: int, name: str, username: str | None = None,
                             ref_by: int | None = None, is_premium: bool = False):
    async with db.pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM users WHERE id=$1", uid)
        if row:
            un = (username or "").lower() or None
            if row["is_premium"] != is_premium or row["username"] != un or row["name"] != name:
                row = await c.fetchrow("UPDATE users SET is_premium=$1, username=$2, name=$3 WHERE id=$4 RETURNING *",
                                       is_premium, un, name, uid)
            return row
        if ref_by == uid:
            ref_by = None
        if ref_by and not await c.fetchval("SELECT 1 FROM users WHERE id=$1", ref_by):
            ref_by = None
        async with c.transaction():
            row = await c.fetchrow(
                """INSERT INTO users (id, name, username, ref_by, is_premium, server_seed, client_seed)
                   VALUES ($1,$2,$3,$4,$5,$6,$7)
                   ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name RETURNING *, (xmax = 0) AS inserted""",
                uid, name, (username or "").lower() or None, ref_by, is_premium,
                new_server_seed(), secrets.token_hex(8))
            if row["inserted"] and ref_by and settings.get("ref_pay_on") == "start":
                await c.execute("UPDATE users SET ref_paid=TRUE WHERE id=$1", uid)
                await credit(ref_by, ref_bonus(is_premium), "ref_bonus", str(uid), conn=c)
            return row


WAGER_KINDS = {"deposit", "promo", "ref_bonus"}   # эти поступления нужно отыграть x(wager_mult) перед выводом
demo_users: set[int] = set()   # админы с включённым демо-режимом (игры идут по виртуальному балансу)


async def load_demo() -> None:
    async with db.pool.acquire() as c:
        demo_users.update(r["id"] for r in await c.fetch("SELECT id FROM users WHERE demo_mode"))


async def set_demo(uid: int, enabled: bool, balance: int | None = None) -> int:
    async with db.pool.acquire() as c:
        bal = await c.fetchval(
            "UPDATE users SET demo_mode=$1, demo_balance=COALESCE($2, demo_balance) WHERE id=$3 RETURNING demo_balance",
            enabled, balance, uid)
    (demo_users.add if enabled else demo_users.discard)(uid)
    return bal


async def balance(uid: int) -> int:
    col = "demo_balance" if uid in demo_users else "balance"
    async with db.pool.acquire() as c:
        return await c.fetchval(f"SELECT {col} FROM users WHERE id=$1", uid) or 0


async def debit(uid: int, amount: int, kind: str, meta: str = "") -> bool:
    if uid in demo_users and kind == "bet":      # демо: только виртуальный баланс, без транзакций и статистики
        async with db.pool.acquire() as c:
            return await c.fetchval("UPDATE users SET demo_balance = demo_balance - $1 "
                                    "WHERE id=$2 AND demo_balance >= $1 RETURNING id", amount, uid) is not None
    wl = "wager_left = GREATEST(wager_left - $1, 0)," if kind == "bet" else ""    # ставка уменьшает отыгрыш
    async with db.pool.acquire() as c, c.transaction():
        row = await c.fetchval(
            f"UPDATE users SET {wl} balance = balance - $1 WHERE id=$2 AND balance >= $1 RETURNING id",
            amount, uid)
        if row is None:
            return False
        await c.execute("INSERT INTO transactions (user_id, amount, kind, meta) VALUES ($1,$2,$3,$4)",
                        uid, -amount, kind, meta)
        return True


async def credit(uid: int, amount: int, kind: str, meta: str = "", conn=None) -> None:
    if uid in demo_users and kind == "win":
        async with db.pool.acquire() as c:
            await c.execute("UPDATE users SET demo_balance = demo_balance + $1 WHERE id=$2", amount, uid)
        return
    extra = int(amount * float(settings.get("wager_mult"))) if kind in WAGER_KINDS else 0

    async def _do(c):
        await c.execute("UPDATE users SET balance = balance + $1, wager_left = wager_left + $3 WHERE id=$2",
                        amount, uid, extra)
        await c.execute("INSERT INTO transactions (user_id, amount, kind, meta) VALUES ($1,$2,$3,$4)",
                        uid, amount, kind, meta)
    if conn:
        await _do(conn)
    else:
        async with db.pool.acquire() as c, c.transaction():
            await _do(c)


async def next_roll(uid: int):
    """Атомарно берёт следующий nonce. Возвращает (server_seed, client_seed, nonce)."""
    async with db.pool.acquire() as c:
        r = await c.fetchrow(
            "UPDATE users SET nonce = nonce + 1 WHERE id=$1 RETURNING server_seed, client_seed, nonce",
            uid)
        return r["server_seed"], r["client_seed"], r["nonce"]


async def log_round(uid, game, bet, payout, shash, client_seed, nonce):
    if uid in demo_users:
        return
    async with db.pool.acquire() as c:
        await c.execute(
            """INSERT INTO rounds (user_id, game, bet, payout, server_seed_hash, client_seed, nonce)
               VALUES ($1,$2,$3,$4,$5,$6,$7)""",
            uid, game, bet, payout, shash, client_seed, nonce)


async def rotate_seed(uid: int):
    """Раскрывает старый server_seed, ставит новый. Возвращает (old_seed, new_hash)."""
    async with db.pool.acquire() as c, c.transaction():
        old = await c.fetchval("SELECT server_seed FROM users WHERE id=$1 FOR UPDATE", uid)
        new = new_server_seed()
        await c.execute("UPDATE users SET server_seed=$1, nonce=0 WHERE id=$2", new, uid)
        return old, seed_hash(new)


async def current_hash(uid: int):
    async with db.pool.acquire() as c:
        r = await c.fetchrow("SELECT server_seed, client_seed, nonce FROM users WHERE id=$1", uid)
        return seed_hash(r["server_seed"]), r["client_seed"], r["nonce"]


async def finalize_deposit(dep_id: int, allowed: tuple = ("pending",)):
    """Идемпотентно зачисляет депозит. Возвращает запись или None, если уже обработан."""
    async with db.pool.acquire() as c, c.transaction():
        dep = await c.fetchrow(
            "UPDATE deposits SET status='paid' WHERE id=$1 AND status = ANY($2) RETURNING user_id, amount, provider",
            dep_id, list(allowed))
        if not dep:
            return None
        await credit(dep["user_id"], dep["amount"], "deposit", f"{dep['provider']}#{dep_id}", conn=c)
        u = await c.fetchrow("SELECT ref_by, ref_paid, is_premium FROM users WHERE id=$1", dep["user_id"])
        if u["ref_by"] and not u["ref_paid"] and settings.get("ref_pay_on") == "deposit":
            await c.execute("UPDATE users SET ref_paid=TRUE WHERE id=$1", dep["user_id"])
            await credit(u["ref_by"], ref_bonus(u["is_premium"]), "ref_bonus", str(dep["user_id"]), conn=c)
        return dep


async def wager_left(uid: int) -> int:
    async with db.pool.acquire() as c:
        return await c.fetchval("SELECT wager_left FROM users WHERE id=$1", uid) or 0


# ───────── сохранённая ставка и баны ─────────
banned_users: set[int] = set()


async def load_banned() -> None:
    async with db.pool.acquire() as c:
        banned_users.update(r["id"] for r in await c.fetch("SELECT id FROM users WHERE banned"))


async def set_banned(uid: int, flag: bool) -> None:
    async with db.pool.acquire() as c:
        await c.execute("UPDATE users SET banned=$1 WHERE id=$2", flag, uid)
    (banned_users.add if flag else banned_users.discard)(uid)


def _clamp_bet(amt: int) -> int:
    return min(max(amt, settings.get_int("min_bet")), settings.get_int("max_bet"))


async def get_bet(uid: int) -> int:
    async with db.pool.acquire() as c:
        b = await c.fetchval("SELECT bet FROM users WHERE id=$1", uid)
    return _clamp_bet(b or config.DEFAULT_BET)


async def set_bet(uid: int, amt: int) -> int:
    amt = _clamp_bet(amt)
    async with db.pool.acquire() as c:
        await c.execute("UPDATE users SET bet=$1 WHERE id=$2", amt, uid)
    return amt
