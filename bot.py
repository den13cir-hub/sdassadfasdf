import asyncio
import logging
import os
import re
import sqlite3

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from rcon.source import rcon

TOKEN = os.environ["BOT_TOKEN"]          # токен от @BotFather
CHANNEL = "@tallworld"                   # ваш канал
COMMAND = "points give {nick} 1000"       # что выдавать на сервере
REWARD_EFFECTS = [
    "minecraft:title {nick} times 10 70 20",
    'minecraft:title {nick} subtitle {"text":"+1000 рилликов","color":"gold"}',
    'minecraft:title {nick} title {"text":"✔ Награда получена!","color":"green","bold":true}',
    'minecraft:tellraw {nick} [{"text":"\\n★ TallWorld ★\\n","color":"gold","bold":true},{"text":"Тебе начислено ","color":"white"},{"text":"1000 рилликов","color":"yellow","bold":true},{"text":"\\nСпасибо за подписку! С наступающим!\\n","color":"aqua"}]',
    "minecraft:execute at {nick} run particle minecraft:totem_of_undying ~ ~1 ~ 0.5 1 0.5 0.3 100",
    "minecraft:execute at {nick} run playsound minecraft:ui.toast.challenge_complete master {nick} ~ ~ ~ 1 1",
    "minecraft:execute at {nick} run playsound minecraft:entity.firework_rocket.twinkle master {nick} ~ ~ ~ 1 1",
]

RCON_HOST = os.environ["RCON_HOST"]      # IP сервера
RCON_PORT = int(os.environ["RCON_PORT"])
RCON_PASSWORD = os.environ["RCON_PASSWORD"]

db = sqlite3.connect("users.db")
db.execute("CREATE TABLE IF NOT EXISTS given (user_id INTEGER PRIMARY KEY, nick TEXT UNIQUE)")

dp = Dispatcher()

keyboard = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="📢 Подписаться на канал", url=f"https://t.me/{CHANNEL[1:]}", style="primary")],
    [InlineKeyboardButton(text="✅ Проверить подписку", callback_data="check", style="success")],
])


async def play_effects(nick: str, commands: list):
    for command in commands:
        try:
            answer = await asyncio.wait_for(
                rcon(command.replace("{nick}", nick), host=RCON_HOST, port=RCON_PORT, passwd=RCON_PASSWORD),
                timeout=10,
            )
            logging.info("Ответ на эффект: %s", answer)
        except Exception:
            logging.exception("Не удалось показать эффект")
            return


async def is_subscribed(bot: Bot, user_id: int) -> bool:
    member = await bot.get_chat_member(CHANNEL, user_id)
    return member.status in ("member", "administrator", "creator") or (
        member.status == "restricted" and member.is_member
    )


@dp.message(CommandStart(), F.chat.type == "private")
async def start(message: Message):
    await message.answer((
        "🎄 <b>TallWorld » Награды</b> 🎄\n\n"
        "Новогодний подарок за подписку:\n"
        "<blockquote>💰 <b>1000 рилликов</b> на сервере</blockquote>\n"
        "<b>Как получить:</b>\n"
        "1️⃣ Подпишись на канал\n"
        "2️⃣ Нажми «Проверить подписку»\n"
        "3️⃣ Напиши свой ник"
    ), reply_markup=keyboard)


@dp.callback_query(F.data == "check")
async def check(call: CallbackQuery, bot: Bot):
    if not await is_subscribed(bot, call.from_user.id):
        await call.answer("❌ Ты ещё не подписался на канал", show_alert=True)
        return
    await call.answer()
    await bot.send_message(call.from_user.id, "✅ <b>Подписка есть!</b>\n\n🎮 Зайди на сервер и напиши мне свой ник.")


@dp.message(F.text, F.chat.type == "private")
async def give(message: Message, bot: Bot):
    nick = message.text.strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", nick):
        await message.answer("✏️ Ник: <b>3–16</b> латинских букв, цифр или <code>_</code>")
        return
    user_id = message.from_user.id
    if not await is_subscribed(bot, user_id):
        await message.answer("📢 Сначала подпишись на канал.", reply_markup=keyboard)
        return

    try:
        with db:
            db.execute("INSERT INTO given VALUES (?, ?)", (user_id, nick.lower()))
    except sqlite3.IntegrityError:
        await message.answer("🎁 Награда на этот аккаунт или ник уже выдана.")
        return

    try:
        answer = await asyncio.wait_for(
            rcon(COMMAND.format(nick=nick), host=RCON_HOST, port=RCON_PORT, passwd=RCON_PASSWORD),
            timeout=10,
        )
    except Exception:
        logging.exception("Ошибка RCON")
        answer = None

    logging.info("Ответ сервера: %s", answer)
    if answer is None or any(x in answer.lower() for x in ("no player", "not found", "unknown", "не найден")):
        with db:
            db.execute("DELETE FROM given WHERE user_id = ?", (user_id,))
        await message.answer("😕 <b>Не получилось.</b>\nПроверь, что ты на сервере, и отправь ник ещё раз.")
        return
    await play_effects(nick, REWARD_EFFECTS)

    await message.answer(f"🎉 <b>Готово!</b>\n\n💰 1000 рилликов начислено игроку <code>{nick}</code>.\n🎄 С наступающим!")


async def main():
    logging.basicConfig(level=logging.INFO)
    await dp.start_polling(Bot(TOKEN, default=DefaultBotProperties(parse_mode="HTML")))


if __name__ == "__main__":
    asyncio.run(main())
