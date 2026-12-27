import asyncio
import logging

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties

import bot
import link


async def main():
    logging.basicConfig(level=logging.INFO)
    html = DefaultBotProperties(parse_mode="HTML")
    await asyncio.gather(
        bot.dp.start_polling(Bot(bot.TOKEN, default=html), handle_signals=False),
        link.dp.start_polling(Bot(link.TOKEN, default=html), handle_signals=False),
    )


if __name__ == "__main__":
    asyncio.run(main())
