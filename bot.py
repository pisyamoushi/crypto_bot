import asyncio
import logging
from contextlib import suppress

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramUnauthorizedError
from aiogram.types import BotCommand

from config import BOT_TOKEN, TELEGRAM_PROXY
from handlers import router

logger = logging.getLogger(__name__)
PLACEHOLDER_TOKEN = "ВСТАВЬ_ТОКЕН_СЮДА"

COMMANDS = [
    BotCommand(command="start", description="Запуск бота"),
    BotCommand(command="price", description="Цена монеты в USD и RUB"),
    BotCommand(command="convert", description="Конвертер валют"),
    BotCommand(command="top", description="Топ-10 криптовалют"),
    BotCommand(command="help", description="Справка"),
]


def validate_token() -> str:
    if not BOT_TOKEN or BOT_TOKEN == PLACEHOLDER_TOKEN:
        raise SystemExit(
            "Ошибка: BOT_TOKEN не указан. Скопируйте .env.example в .env и вставьте токен от @BotFather."
        )
    return BOT_TOKEN


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    )
    token = validate_token()
    session = AiohttpSession(proxy=TELEGRAM_PROXY or None)
    bot = Bot(
        token=token,
        session=session,
        default=DefaultBotProperties(
            parse_mode=ParseMode.HTML,
            link_preview_is_disabled=True,
        ),
    )
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    try:
        with suppress(TelegramAPIError):
            await bot.set_my_commands(COMMANDS)
        await dispatcher.start_polling(bot)
    except TelegramUnauthorizedError:
        logger.critical("Неверный BOT_TOKEN. Проверьте значение в файле .env.")
        raise SystemExit(1) from None
    except TelegramAPIError as error:
        logger.critical("Ошибка Telegram API: %s", error)
        raise SystemExit(1) from None
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
