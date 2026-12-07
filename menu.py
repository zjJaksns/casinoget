import asyncio
import io
import time

from PIL import Image
from aiogram import Router, F
from aiogram.filters import CommandStart, CommandObject, Command
from aiogram.types import Message, CallbackQuery, BufferedInputFile, FSInputFile
from app.core import config, ledger, db, settings
from app.core.config import fmt
from app.bot.state import crash_games
from app.bot import banner
from app.bot.keyboards import main_kb, games_kb, profile_kb

router = Router()


def _name(m: Message) -> str:
    u = m.from_user
    return u.full_name + (f" @{u.username}" if u.username else "")


_start_photo_id: str | None = None      # file_id баннера: после первой отправки шлём мгновенно


async def _send_start(m: Message, text: str):
    global _start_photo_id
    kb = main_kb if m.chat.type == "private" else None
    try:
        if _start_photo_id:
            await m.answer_photo(_start_photo_id, caption=text, reply_markup=kb)
        else:
            msg = await m.answer_photo(FSInputFile(banner.BRAND_DIR / "banner.png"), caption=text, reply_markup=kb)
            _start_photo_id = msg.photo[-1].file_id
    except Exception:
        await m.answer(text, reply_markup=kb)


@router.message(CommandStart())
async def start(m: Message, command: CommandObject):
    ref = int(command.args) if command.args and command.args.isdigit() else None
    await ledger.get_or_create_user(m.from_user.id, _name(m), m.from_user.username, ref, bool(m.from_user.is_premium))
    bal = fmt(await ledger.balance(m.from_user.id))
    await _send_start(m, f"{games_tag(m.from_user.id)}🎰 <b>LIBERAL GRAM</b>\n<i>крипто-казино в Telegram</i>\n\n"
                         f"💰 Баланс: <b>{bal} {config.CUR}</b>\n🎮 Краш · Мины · Кости · Футбол · Куб\n\n"
                         "<i>18+ · играйте ответственно</i>")


def games_tag(uid: int) -> str:
    return "🧪 <b>DEMO</b> · " if uid in ledger.demo_users else ""


_avatar_cache: dict[int, tuple[float, bytes | None]] = {}


async def _avatar(bot, uid: int):
    hit = _avatar_cache.get(uid)
    if hit and time.monotonic() - hit[0] < 600:
        data = hit[1]
    else:
        data = None
        try:
            photos = await bot.get_user_profile_photos(uid, limit=1)
            if photos.total_count:
                f = await bot.get_file(photos.photos[0][-1].file_id)
                data = (await bot.download_file(f.file_path)).read()
        except Exception:
            data = None
        if len(_avatar_cache) > 2000:
            _avatar_cache.clear()
        _avatar_cache[uid] = (time.monotonic(), data)
    return Image.open(io.BytesIO(data)) if data else None


@router.message(F.text == "👤 Профиль")
async def profile(m: Message, bot, user=None):
    user = user or m.from_user
    name = user.full_name + (f" @{user.username}" if user.username else "")
    u = await ledger.get_or_create_user(user.id, name, user.username, None, bool(user.is_premium))
    uid = user.id
    async with db.pool.acquire() as c:
        refs = await c.fetchval("SELECT count(*) FROM users WHERE ref_by=$1", uid)
        r = await c.fetchrow("SELECT count(*) n, COALESCE(sum(bet),0) bets, COALESCE(sum(payout),0) pay "
                             "FROM rounds WHERE user_id=$1", uid)
        dep = await c.fetchval("SELECT COALESCE(sum(amount),0) FROM deposits WHERE user_id=$1 AND status='paid'", uid)
        wd = await c.fetchval("SELECT COALESCE(sum(amount),0) FROM withdrawals WHERE user_id=$1 AND status='paid'", uid)
    private = m.chat.type == "private"
    kb = profile_kb() if private else None
    caption = (f"{games_tag(uid)}👤 <b>Профиль</b> · <code>{u['id']}</code>\n\n"
               f"💰 Баланс: <b>{fmt(u['balance'])} {config.CUR}</b>\n"
               f"📊 Оборот: {fmt(r['bets'])} {config.CUR}\n🤝 Рефералов: {refs}"
               + (f"\n🎯 Осталось отыграть: {fmt(u['wager_left'])} {config.CUR}" if u["wager_left"] > 0 else "")
               + (f"\n🧪 Демо-баланс: {fmt(u['demo_balance'])}" if uid in ledger.demo_users else "")
               + (f"\n\n⚙️ <b>Лимиты</b>\n• Мин. вывод: {fmt(settings.get_int('min_withdraw'))} {config.CUR}"
                  f"\n• Ставка: {fmt(settings.get_int('min_bet'))} – {fmt(settings.get_int('max_bet'))} {config.CUR}"
                  f"\n• Макс. выигрыш за ставку: {fmt(settings.get_int('max_win'))} {config.CUR}" if private else "")
               + ("" if private else "\n\nПополнение и вывод — в личке бота."))
    try:
        photo = await _avatar(bot, uid)
        img = await asyncio.to_thread(
            banner.make_profile_banner, user.full_name, user.username, photo,
            r["bets"] / config.MICRO, r["n"], (r["pay"] - r["bets"]) / config.MICRO,
            dep / config.MICRO, wd / config.MICRO, config.CUR, bool(user.is_premium))
        data = await asyncio.to_thread(banner.to_png_bytes, img)
        await m.answer_photo(BufferedInputFile(data, "profile.png"), caption=caption, reply_markup=kb)
    except Exception:
        await m.answer(caption, reply_markup=kb)      # без баннера бот всё равно работает


@router.message(F.text == "🫂 Пригласить друга")
async def invite(m: Message, bot, user=None):
    user = user or m.from_user
    me = await bot.me()
    async with db.pool.acquire() as c:
        n = await c.fetchval("SELECT count(*) FROM users WHERE ref_by=$1", user.id)
    await m.answer(f"🫂 <b>Пригласить друга</b>\nВам — {fmt(settings.get_int('ref_bonus'))} за друга, "
                   f"{fmt(settings.get_int('ref_bonus_premium'))} за друга с Telegram Premium"
                   + (" (после его первого депозита)" if settings.get("ref_pay_on") == "deposit" else "")
                   + f".\nПриглашено: {n}\n\n"
                   f"https://t.me/{me.username}?start={user.id}")


@router.message(F.text == "🏆 Топ")
async def top(m: Message):
    async with db.pool.acquire() as c:
        rows = await c.fetch("SELECT ref_by, count(*) n FROM users WHERE ref_by IS NOT NULL "
                             "GROUP BY ref_by ORDER BY n DESC LIMIT 10")
        names = {r["ref_by"]: await c.fetchval("SELECT name FROM users WHERE id=$1", r["ref_by"]) for r in rows}
    lines = [f"{i}. {names[r['ref_by']]} · {r['n']} чел." for i, r in enumerate(rows, 1)]
    await m.answer("⭐ <b>Лига приглашений</b>\n\n" + ("\n".join(lines) or "Пока пусто"))


@router.message(F.text == "🔐 Честность")
@router.message(Command("seed"))
async def fairness(m: Message, user=None):
    h, cs, n = await ledger.current_hash((user or m.from_user).id)
    await m.answer("🔐 <b>Provably fair</b>\nКаждый исход = HMAC-SHA256(server_seed, client_seed:nonce).\n"
                   f"Хеш серверного сида: <code>{h}</code>\nClient seed: <code>{cs}</code>\nNonce: {n}\n\n"
                   "/newseed — раскрыть текущий server seed и сгенерировать новый (можно проверить все раунды).\n\n"
                   "⚽🏀🎲🎳🎯🎰 Игры на эмодзи Telegram: исход определяет сервер Telegram, бот на него не влияет.")


@router.message(Command("newseed"))
async def newseed(m: Message):
    async with db.pool.acquire() as c:
        busy = await c.fetchval("SELECT 1 FROM mines_games WHERE user_id=$1", m.from_user.id)
    if busy or m.from_user.id in crash_games:
        return await m.answer("Сначала завершите текущую игру: иначе раскроется её результат.")
    old, new_hash = await ledger.rotate_seed(m.from_user.id)
    await m.answer(f"Раскрытый server seed:\n<code>{old}</code>\n\nНовый хеш:\n<code>{new_hash}</code>")
