import asyncio
import os
import sqlite3

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

TOKEN = os.environ["BOT_TOKEN"]          # токен от @BotFather
CHANNEL = "@your_channel"                # ваш канал
REWARD = "Ваш промокод: TALL2027"        # награда

db = sqlite3.connect("users.db")
db.execute("CREATE TABLE IF NOT EXISTS rewarded (user_id INTEGER PRIMARY KEY)")

dp = Dispatcher()

keyboard = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="Подписаться", url=f"https://t.me/{CHANNEL[1:]}")],
    [InlineKeyboardButton(text="Проверить подписку", callback_data="check")],
])


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer("Подпишись на канал и получи награду!", reply_markup=keyboard)


@dp.callback_query(F.data == "check")
async def check(call: CallbackQuery, bot: Bot):
    member = await bot.get_chat_member(CHANNEL, call.from_user.id)
    subscribed = member.status in ("member", "administrator", "creator") or (
        member.status == "restricted" and member.is_member
    )
    if not subscribed:
        await call.answer("Ты ещё не подписался", show_alert=True)
        return

    cursor = db.execute("INSERT OR IGNORE INTO rewarded VALUES (?)", (call.from_user.id,))
    db.commit()
    if cursor.rowcount == 0:
        await call.answer("Ты уже получал награду", show_alert=True)
        return

    await call.answer()
    await bot.send_message(call.from_user.id, REWARD)


async def main():
    await dp.start_polling(Bot(TOKEN))


if __name__ == "__main__":
    asyncio.run(main())
