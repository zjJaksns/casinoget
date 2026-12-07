from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.core import config

router = Router()


@router.message(Command("cancel"))
async def cancel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Отменено.")


@router.message(Command("id"))
async def my_id(m: Message):
    admin = "да" if m.from_user.id in config.ADMIN_IDS else "нет"
    await m.answer(f"Ваш ID: <code>{m.from_user.id}</code>\nАдмин: {admin}\n"
                   f"Админов в настройках: {len(config.ADMIN_IDS)}")
