import asyncio
import json
import logging
import os
import re
import secrets
import sqlite3
import time

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from rcon.source import rcon

TOKEN = os.environ["LINK_TOKEN"]         # токен бота привязки
RCON_HOST = os.environ["RCON_HOST"]
RCON_PORT = int(os.environ["RCON_PORT"])
RCON_PASSWORD = os.environ["RCON_PASSWORD"]

CODE_LIFETIME = 300   # код действует 5 минут
COOLDOWN = 60         # новый код не чаще раза в минуту
ATTEMPTS = 3          # попыток ввести код

db = sqlite3.connect("links.db")
db.execute("CREATE TABLE IF NOT EXISTS links (user_id INTEGER PRIMARY KEY, nick TEXT UNIQUE COLLATE NOCASE)")

CODE_EFFECTS = [
    'minecraft:title {nick} actionbar {"text":"✉ Код привязки отправлен в чат","color":"yellow"}',
    "minecraft:execute at {nick} run playsound minecraft:block.note_block.chime master {nick} ~ ~ ~ 1 1.2",
]

LINKED_EFFECTS = [
    "minecraft:title {nick} times 10 70 20",
    'minecraft:title {nick} subtitle {"text":"Telegram подключён","color":"aqua"}',
    'minecraft:title {nick} title {"text":"✔ Аккаунт привязан!","color":"green","bold":true}',
    "minecraft:execute at {nick} run particle minecraft:happy_villager ~ ~1 ~ 0.6 1 0.6 0 80",
    "minecraft:execute at {nick} run playsound minecraft:entity.player.levelup master {nick} ~ ~ ~ 1 1",
]

dp = Dispatcher()
pending = {}     # user_id -> [ник, код, до какого времени, осталось попыток]
last_sent = {}   # ник или user_id -> когда отправляли код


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


async def send_code(nick: str, code: str) -> bool:
    text = json.dumps([
        {"text": "\n★ TallWorld ★\n", "color": "gold", "bold": True},
        {"text": "Код привязки Telegram: ", "color": "white"},
        {"text": code, "color": "yellow", "bold": True},
        {"text": "\nЕсли это не вы, никому не сообщайте код.\n", "color": "gray"},
    ], ensure_ascii=False)
    try:
        answer = await asyncio.wait_for(
            rcon(f"minecraft:tellraw {nick} {text}", host=RCON_HOST, port=RCON_PORT, passwd=RCON_PASSWORD),
            timeout=10,
        )
    except Exception:
        logging.exception("Ошибка RCON")
        return False
    # при успехе tellraw отвечает пустой строкой
    if answer.strip():
        logging.info("Ответ сервера: %s", answer)
        return False
    return True


def linked_nick(user_id: int):
    row = db.execute("SELECT nick FROM links WHERE user_id = ?", (user_id,)).fetchone()
    return row[0] if row else None


@dp.message(CommandStart(), F.chat.type == "private")
async def start(message: Message):
    nick = linked_nick(message.from_user.id)
    if nick:
        await message.answer(f"🔗 Привязан аккаунт <code>{nick}</code>.\n\nОтвязать: /unlink")
        return
    await message.answer(
        "🍀 <b>TallWorld | Привязка аккаунта</b>\n\n"
        "1️⃣ Зайди на сервер\n"
        "2️⃣ Напиши мне свой ник\n"
        "3️⃣ Пришли код, который появится в чате игры"
    )


@dp.message(Command("unlink"), F.chat.type == "private")
async def unlink(message: Message):
    with db:
        removed = db.execute("DELETE FROM links WHERE user_id = ?", (message.from_user.id,)).rowcount
    await message.answer("✅ Аккаунт отвязан." if removed else "У тебя нет привязанного аккаунта.")


@dp.message(F.text, F.chat.type == "private")
async def handle_text(message: Message):
    user_id = message.from_user.id
    text = message.text.strip()

    if linked_nick(user_id):
        await message.answer("🔗 Аккаунт уже привязан. Отвязать: /unlink")
        return

    request = pending.get(user_id)
    if request and re.fullmatch(r"\d{6}", text):
        nick, code, expires, _ = request
        if time.time() > expires:
            del pending[user_id]
            await message.answer("⌛ Код устарел. Отправь ник ещё раз.")
        elif text != code:
            request[3] -= 1
            if request[3] <= 0:
                del pending[user_id]
                await message.answer("❌ Попытки кончились. Отправь ник ещё раз через минуту.")
            else:
                await message.answer(f"❌ Неверный код. Осталось попыток: {request[3]}")
        else:
            del pending[user_id]
            try:
                with db:
                    db.execute("INSERT INTO links VALUES (?, ?)", (user_id, nick))
            except sqlite3.IntegrityError:
                await message.answer("❌ Этот ник уже привязан к другому Telegram.")
                return
            await play_effects(nick, LINKED_EFFECTS)
            await message.answer(f"🎉 <b>Готово!</b> Аккаунт <code>{nick}</code> привязан.")
        return

    if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", text):
        await message.answer("✏️ Напиши ник: 3–16 латинских букв, цифр или <code>_</code>")
        return

    if db.execute("SELECT 1 FROM links WHERE nick = ?", (text,)).fetchone():
        await message.answer("❌ Этот ник уже привязан к другому Telegram.")
        return

    now = time.time()
    keys = (user_id, text.lower())
    if any(now - last_sent.get(key, 0) < COOLDOWN for key in keys):
        await message.answer("⏳ Подожди минуту перед новым кодом.")
        return
    for key in keys:
        last_sent[key] = now

    code = f"{secrets.randbelow(1_000_000):06d}"
    if not await send_code(text, code):
        await message.answer("😕 Не получилось. Проверь, что ты на сервере, и попробуй через минуту.")
        return
    pending[user_id] = [text, code, now + CODE_LIFETIME, ATTEMPTS]
    await play_effects(text, CODE_EFFECTS)
    await message.answer("📩 Код отправлен тебе в чат на сервере. Пришли его сюда.")


async def main():
    logging.basicConfig(level=logging.INFO)
    await dp.start_polling(Bot(TOKEN, default=DefaultBotProperties(parse_mode="HTML")))


if __name__ == "__main__":
    asyncio.run(main())
