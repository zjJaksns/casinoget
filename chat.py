"""Игра в чатах. Достаточно написать название игры («куб», «футбол», «слоты», «краш»...): бот предложит ставку
и исход кнопками, кнопки работают только у того, кто начал. Можно сразу с параметрами: «куб 1 чет», «футбол 1 гол», «слоты 1».
Чтобы бот видел слова без слеша, в @BotFather: /setprivacy → Disable."""
import html

from aiogram import Router, F, Bot
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton as B

from app.core import config, ledger, settings
from app.core.config import fmt, to_micro
from app.games import dice as dice_math
from app.bot.handlers import emoji_games, games, menu, promo

router = Router()

TG_GAMES = ("football", "basket", "cube", "bowling", "darts", "slots")
GAME_CMDS = ("crash", "dice", "mines") + TG_GAMES
ALIASES = {"краш": "crash", "кости": "dice", "мины": "mines", "футбол": "football", "баскетбол": "basket",
           "куб": "cube", "боулинг": "bowling", "дартс": "darts", "слоты": "slots", "слот": "slots",
           "профиль": "profile", "баланс": "balance", "топ": "top"}
TITLE = {"crash": "🚀 Краш", "dice": "🎯 Кости 50/50", "mines": "💣 Мины", **emoji_games.TITLE}
WORD = {"crash": "краш", "dice": "кости", "mines": "мины", "football": "футбол", "basket": "баскетбол",
        "cube": "куб", "bowling": "боулинг", "darts": "дартс", "slots": "слоты"}

GOAL_WORDS = {"гол": "goal", "goal": "goal", "г": "goal", "попал": "goal", "п": "goal",
              "мимо": "miss", "miss": "miss", "м": "miss"}
NUM_WORDS = {"м": "lt", "меньше": "lt", "lt": "lt", "б": "gt", "больше": "gt", "gt": "gt",
             "чет": "even", "чёт": "even", "even": "even", "нечет": "odd", "нечёт": "odd", "odd": "odd",
             "страйк": "n6", "яблочко": "n6"}
DICE_SIDES = {"lt": "lt", "m": "lt", "м": "lt", "<": "lt", "меньше": "lt",
              "gt": "gt", "b": "gt", "б": "gt", ">": "gt", "больше": "gt"}

HELP = ("📋 <b>Как играть в чате</b>\n"
        "Просто напиши название игры: <b>куб</b>, <b>футбол</b>, <b>баскетбол</b>, <b>боулинг</b>, <b>дартс</b>, "
        "<b>слоты</b>, <b>краш</b>, <b>кости</b>, <b>мины</b>, и бот предложит ставку и исход кнопками.\n"
        "Или сразу: «куб 1 чет», «футбол 1 гол», «слоты 1», «краш 1», «мины 1 3», «кости 1 м».\n\n"
        "профиль · баланс · топ · /promo КОД · /referral\n"
        "Пополнение и вывод — в личке бота.")


def _parse_choice(game: str, raw: str | None):
    """Возвращает (choice | None, ошибка_формата: bool)."""
    if game == "slots":
        return "spin", False
    if not raw:
        return None, False
    raw = raw.lower()
    if game == "dice":
        c = DICE_SIDES.get(raw)
    elif game in ("football", "basket"):
        c = GOAL_WORDS.get(raw)
    elif game in ("cube", "bowling", "darts"):
        c = NUM_WORDS.get(raw) or (f"n{raw}" if raw in list("123456") else None)
    elif game == "mines":
        c = raw if raw in ("3", "5", "10") else None
    else:
        c = None
    return c, c is None


# ───────── кнопочное меню (только для владельца) ─────────
def _header(name: str) -> str:
    return f"👤 {html.escape(name)}\n"


def bet_kb(owner: int, game: str) -> InlineKeyboardMarkup:
    lo, hi = settings.get_int("min_bet"), settings.get_int("max_bet")
    btns = [B(text=f"🪙 {fmt(a)}", callback_data=f"gm:{owner}:{game}:{a}", style="primary")
            for a in config.BET_PRESETS if lo <= a <= hi]
    return InlineKeyboardMarkup(inline_keyboard=[btns[i:i + 3] for i in range(0, len(btns), 3)])


def choice_kb(owner: int, game: str, amt: int) -> InlineKeyboardMarkup:
    if game == "dice":
        m = dice_math.payout_mult(games.edge_even())
        rows = [[B(text=f"⬇️ Меньше 50 · x{m:.2f}", callback_data=f"gx:{owner}:dice:{amt}:lt", style="primary"),
                 B(text=f"⬆️ Больше 50 · x{m:.2f}", callback_data=f"gx:{owner}:dice:{amt}:gt", style="success")]]
    elif game == "mines":
        rows = [[B(text=f"{n} 💣", callback_data=f"gx:{owner}:mines:{amt}:{n}") for n in (3, 5, 10)]]
    else:
        rows = emoji_games.build_rows(game, lambda ch: f"gx:{owner}:{game}:{amt}:{ch}", amt)
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def run_game(bot: Bot, msg: Message, uid: int, name: str, game: str, amt: int,
                   choice: str | None, edit: bool) -> str | None:
    """Запускает игру. edit=True — работаем в сообщении с меню, False — отвечаем на команду."""
    if game == "crash":
        return await games.start_crash(uid, amt, msg, edit=edit, name=name)
    if game == "mines":
        return await games.start_mines(uid, amt, int(choice), msg, edit=edit, name=name)
    if game == "dice":
        err, text = await games.do_dice(uid, amt, choice)
        if not err:
            text = f"{_header(name)}{text}"
            await (msg.edit_text(text) if edit else msg.reply(text))
        return err
    if edit:
        await msg.edit_text(f"{_header(name)}{emoji_games.EMOJI[game]} Бросаем...")
    err, text = await emoji_games.play(bot, msg.chat.id, uid, name, amt, game, choice, group=True)
    if not err:
        await msg.answer(text)
    return err


async def _ensure(m: Message):
    u = m.from_user
    name = u.full_name + (f" @{u.username}" if u.username else "")
    await ledger.get_or_create_user(u.id, name, u.username, None, bool(u.is_premium))


@router.callback_query(F.data.regexp(r"^gm:\d+:[a-z]+:\d+$"))
async def on_bet(c: CallbackQuery, bot: Bot):
    _, owner, game, amt = c.data.split(":")
    owner, amt = int(owner), int(amt)
    if c.from_user.id != owner:
        return await c.answer("Это не ваше меню. Напишите название игры сами.", show_alert=True)
    if game not in GAME_CMDS:
        return await c.answer("Ошибка", show_alert=True)
    if err := games.bet_error(amt):
        return await c.answer(err, show_alert=True)
    name = c.from_user.full_name
    if game in ("crash", "slots"):                       # исход выбирать не нужно
        if err := await run_game(bot, c.message, owner, name, game, amt, "spin" if game == "slots" else None, edit=True):
            return await c.answer(err, show_alert=True)
        return await c.answer()
    await c.message.edit_text(f"{_header(name)}{TITLE[game]} · ставка {fmt(amt)} {config.CUR}\nВыберите исход:",
                              reply_markup=choice_kb(owner, game, amt))
    await c.answer()


@router.callback_query(F.data.regexp(r"^gx:\d+:[a-z]+:\d+:\w+$"))
async def on_choice(c: CallbackQuery, bot: Bot):
    _, owner, game, amt, choice = c.data.split(":")
    owner, amt = int(owner), int(amt)
    if c.from_user.id != owner:
        return await c.answer("Это не ваше меню. Напишите название игры сами.", show_alert=True)
    await c.answer()
    err = await run_game(bot, c.message, owner, c.from_user.full_name, game, amt, choice, edit=True)
    if err:
        await c.message.answer(f"⚠️ {err}")


# ───────── разбор команд ─────────
async def dispatch(m: Message, bot: Bot, cmd: str, args: str):
    uid, name = m.from_user.id, m.from_user.full_name
    await _ensure(m)
    parts = args.split()

    if cmd in GAME_CMDS:
        amt = to_micro(parts[0]) if parts else None
        if parts and not amt:
            return await m.reply(f"Не понял ставку. Пример: «{WORD[cmd]} 1»")
        if not amt:                                           # просто «куб» → предложить ставку
            return await m.answer(f"{_header(name)}{TITLE[cmd]}\nВыберите ставку ({config.CUR}):",
                                  reply_markup=bet_kb(uid, cmd))
        if err := games.bet_error(amt):
            return await m.reply(err)
        choice, bad = _parse_choice(cmd, parts[1] if len(parts) > 1 else None)
        if bad:
            return await m.reply("Не понял исход. Напишите игру без исхода, и я предложу кнопки.")
        if cmd != "crash" and not choice:                     # «куб 1» → предложить исход
            return await m.answer(f"{_header(name)}{TITLE[cmd]} · ставка {fmt(amt)} {config.CUR}\nВыберите исход:",
                                  reply_markup=choice_kb(uid, cmd, amt))
        if err := await run_game(bot, m, uid, name, cmd, amt, choice, edit=False):
            await m.reply(err)
    elif cmd == "profile":
        await menu.profile(m, bot)
    elif cmd == "balance":
        await m.reply(f"{games.tag(uid)}💰 Баланс: <b>{fmt(await ledger.balance(uid))} {config.CUR}</b>")
    elif cmd == "top":
        await menu.top(m)
    elif cmd == "referral":
        await menu.invite(m, bot)
    elif cmd == "promo":
        if not parts:
            return await m.reply("Пример: /promo КОД")
        await m.reply(await promo.redeem(uid, parts[0]))
    elif cmd in ("commands", "help"):
        await m.answer(HELP)


@router.message(Command("dice", "crash", "mines", "football", "basket", "cube", "bowling", "darts", "slots",
                        "profile", "balance", "top", "referral", "promo", "commands", "help"))
async def commands(m: Message, command: CommandObject, bot: Bot):
    await dispatch(m, bot, command.command, command.args or "")


@router.message(Command("play"), F.chat.type != "private")      # в личке /play открывает игровой центр (hub.py)
async def play_in_group(m: Message):
    await m.answer(HELP)


@router.message(F.text.regexp(r"(?i)^(краш|кости|мины|футбол|баскетбол|куб|боулинг|дартс|слоты|слот|профиль|баланс|топ)(\s|$)"))
async def aliases(m: Message, bot: Bot):
    word, _, rest = m.text.partition(" ")
    cmd = ALIASES[word.lower()]
    rest = rest.strip()
    first = rest.split()[0] if rest else ""
    # в обычной болтовне («топ 5 игр», «куб рубика») молчим: реагируем на слово или на слово + число
    if cmd in GAME_CMDS:
        if rest and not to_micro(first):
            return
    elif rest:
        return
    await dispatch(m, bot, cmd, rest)
