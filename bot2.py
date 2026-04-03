import asyncio
import re
import os
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 458432402

if not BOT_TOKEN:
    raise RuntimeError("Не найден BOT_TOKEN в переменных окружения.")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


class ComplaintStates(StatesGroup):
    waiting_for_complaint = State()
    waiting_for_evidence = State()


def extract_user_id_from_reply(message):
    source_text = (message.text or message.caption or "").strip()
    match = re.search(r"ID:\s*(\d+)", source_text)
    if not match:
        return None
    return int(match.group(1))


@dp.message(CommandStart())
async def start_complaint(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Здравствуйте!\n\n"
        "Напишите свою жалобу - мы обязательно ее рассмотрим.\n\n"
        "Если вы засекли грубое нарушение правил, просим предоставить доказательства!"
    )
    await state.set_state(ComplaintStates.waiting_for_complaint)


@dp.message(ComplaintStates.waiting_for_complaint, F.text)
async def process_complaint(message: types.Message, state: FSMContext):
    complaint_text = message.text.strip()
    await state.update_data(complaint=complaint_text)
    
    admin_text = (
        "НОВАЯ ЖАЛОБА!\n\n"
        f"ID: {message.from_user.id}\n"
        f"Имя: {message.from_user.first_name}\n"
        f"Юзернейм: @{message.from_user.username if message.from_user.username else 'нет'}\n\n"
        f"Текст жалобы:\n{complaint_text}\n\n"
        "Чтобы ответить пользователю - нажми 'Ответить' на это сообщение."
    )
    
    await bot.send_message(ADMIN_ID, admin_text)
    
    await message.answer(
        "Жалоба принята! Мы рассмотрим её в ближайшее время.\n\n"
        "Если у вас есть доказательства (фото), отправьте их сейчас одним сообщением.\n"
        "Если доказательств нет, просто напишите 'Нет доказательств'."
    )
    await state.set_state(ComplaintStates.waiting_for_evidence)


@dp.message(ComplaintStates.waiting_for_evidence, F.photo)
async def process_evidence_photo(message: types.Message, state: FSMContext):
    photo = message.photo[-1]
    file_id = photo.file_id
    
    user_data = await state.get_data()
    complaint_text = user_data.get('complaint', 'не указан')
    
    await bot.send_message(
        ADMIN_ID,
        f"ДОКАЗАТЕЛЬСТВО к жалобе от ID: {message.from_user.id}\n\nТекст жалобы: {complaint_text}"
    )
    await bot.send_photo(ADMIN_ID, photo=file_id, caption="Доказательство (фото)")
    
    await message.answer(
        "Спасибо! Доказательства получены и будут приложены к жалобе.\n"
        "Мы рассмотрим ваше обращение в ближайшее время."
    )
    await state.clear()


@dp.message(ComplaintStates.waiting_for_evidence, F.text)
async def process_evidence_text(message: types.Message, state: FSMContext):
    evidence_text = message.text.strip()
    
    if evidence_text.lower() in ["нет доказательств", "нет", "не знаю"]:
        user_data = await state.get_data()
        await bot.send_message(
            ADMIN_ID,
            f"Доказательств к жалобе от ID: {message.from_user.id} НЕТ.\n\nТекст жалобы: {user_data.get('complaint', 'не указан')}"
        )
        await message.answer("Жалоба принята без доказательств. Мы рассмотрим её в ближайшее время.")
        await state.clear()
    else:
        await state.update_data(evidence=evidence_text)
        user_data = await state.get_data()
        await bot.send_message(
            ADMIN_ID,
            f"ДОКАЗАТЕЛЬСТВО (текст) к жалобе от ID: {message.from_user.id}\n\n"
            f"Текст жалобы: {user_data.get('complaint', 'не указан')}\n\n"
            f"Доказательство: {evidence_text}"
        )
        await message.answer("Спасибо! Доказательства получены. Жалоба на рассмотрении.")
        await state.clear()


@dp.message(F.reply_to_message)
async def handle_admin_reply(message: types.Message):
    if not message.from_user or message.from_user.id != ADMIN_ID:
        return

    if not message.text:
        await message.answer("Ответьте пользователю текстом.")
        return

    user_id = extract_user_id_from_reply(message.reply_to_message)
    if user_id is None:
        await message.answer("Не удалось найти ID пользователя. Отвечайте на сообщение от пользователя.")
        return

    reply_text = f"Ответ от администратора:\n\n{message.text}"

    try:
        await bot.send_message(user_id, reply_text)
        await message.answer("Ответ отправлен пользователю.")
    except Exception as e:
        await message.answer(f"Ошибка при отправке: {e}")


@dp.message()
async def forward_to_admin(message: types.Message, state: FSMContext):
    if message.from_user and message.from_user.id == ADMIN_ID:
        return

    current_state = await state.get_state()
    if current_state is not None:
        return

    await message.forward(ADMIN_ID)
    await bot.send_message(
        ADMIN_ID,
        f"Сообщение от пользователя ID: {message.from_user.id}",
    )
    await message.answer("Сообщение передано администратору.")


async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    print("Бот для жалоб запущен!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())