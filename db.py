import asyncpg
from app.core import config

pool: asyncpg.Pool | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id BIGINT PRIMARY KEY,
    name TEXT,
    username TEXT,
    balance BIGINT NOT NULL DEFAULT 0 CHECK (balance >= 0),
    ref_by BIGINT,
    ref_paid BOOLEAN NOT NULL DEFAULT FALSE,
    is_premium BOOLEAN NOT NULL DEFAULT FALSE,
    demo_mode BOOLEAN NOT NULL DEFAULT FALSE,
    wager_left BIGINT NOT NULL DEFAULT 0,
    bet BIGINT NOT NULL DEFAULT 1000000,
    banned BOOLEAN NOT NULL DEFAULT FALSE,
    demo_balance BIGINT NOT NULL DEFAULT 1000000000 CHECK (demo_balance >= 0),
    server_seed TEXT NOT NULL,
    client_seed TEXT NOT NULL,
    nonce BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS transactions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    amount BIGINT NOT NULL,
    kind TEXT NOT NULL,
    meta TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS deposits (
    id BIGSERIAL PRIMARY KEY,
    provider TEXT NOT NULL,            -- cryptobot | xrocket | laveshka
    invoice_id TEXT NOT NULL,
    user_id BIGINT NOT NULL,
    amount BIGINT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | new | review | paid | rejected | expired
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (provider, invoice_id)
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS promos (
    code TEXT PRIMARY KEY,
    amount BIGINT NOT NULL,
    max_uses INT NOT NULL,
    used INT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS promo_uses (
    code TEXT NOT NULL,
    user_id BIGINT NOT NULL,
    PRIMARY KEY (code, user_id)
);
CREATE TABLE IF NOT EXISTS withdrawals (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    amount BIGINT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS mines_games (
    user_id BIGINT PRIMARY KEY,
    bet BIGINT NOT NULL,
    mines INT NOT NULL,
    mine_cells INT[] NOT NULL,
    opened INT[] NOT NULL DEFAULT '{}',
    seed_hash TEXT NOT NULL,
    client_seed TEXT NOT NULL,
    nonce BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS rounds (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    game TEXT NOT NULL,
    bet BIGINT NOT NULL,
    payout BIGINT NOT NULL,
    server_seed_hash TEXT NOT NULL,
    client_seed TEXT NOT NULL,
    nonce BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


async def init() -> None:
    global pool
    pool = await asyncpg.create_pool(config.DATABASE_URL, min_size=2, max_size=10)
    async with pool.acquire() as c:
        await c.execute(SCHEMA)
        await c.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_premium BOOLEAN NOT NULL DEFAULT FALSE")
        await c.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS bet BIGINT NOT NULL DEFAULT 1000000")
        await c.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS banned BOOLEAN NOT NULL DEFAULT FALSE")
        await c.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS wager_left BIGINT NOT NULL DEFAULT 0")
        await c.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS demo_mode BOOLEAN NOT NULL DEFAULT FALSE")
        await c.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS demo_balance BIGINT NOT NULL DEFAULT 1000000000")
