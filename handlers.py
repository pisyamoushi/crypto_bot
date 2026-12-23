import logging
import math
from contextlib import suppress
from decimal import Decimal, InvalidOperation
from html import escape

from aiogram import Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.types import ErrorEvent, Message

from api import (
    CoinNotFoundError,
    CryptoAPIError,
    convert_currency,
    get_coin_price,
    get_top_coins,
)

router = Router()
logger = logging.getLogger(__name__)

START_TEXT = (
    "👋 <b>Добро пожаловать в Crypto Bot!</b>\n\n"
    "Я помогу узнать актуальный курс криптовалют и быстро сконвертировать сумму.\n\n"
    "<b>Доступные команды:</b>\n"
    "💰 /price &lt;монета&gt; — цена в USD и RUB\n"
    "🔄 /convert &lt;сумма&gt; &lt;из&gt; &lt;в&gt; — конвертер валют\n"
    "🏆 /top — топ-10 монет по капитализации\n"
    "ℹ️ /help — подробная инструкция\n\n"
    "<b>Примеры:</b>\n"
    "<code>/price bitcoin</code>\n"
    "<code>/convert 0.5 btc usd</code>\n"
    "<code>/convert 1000 rub eth</code>"
)

HELP_TEXT = (
    "ℹ️ <b>Справка по командам</b>\n\n"
    "💰 <b>/price &lt;монета&gt;</b>\n"
    "Показывает текущую цену монеты в USD и RUB, изменение за 24 часа и капитализацию.\n"
    "Пример: <code>/price bitcoin</code> или <code>/price btc</code>\n\n"
    "🔄 <b>/convert &lt;сумма&gt; &lt;из&gt; &lt;в&gt;</b>\n"
    "Конвертирует сумму между криптовалютами и фиатными валютами.\n"
    "Примеры:\n"
    "<code>/convert 0.5 btc usd</code>\n"
    "<code>/convert 1000 rub eth</code>\n\n"
    "🏆 <b>/top</b>\n"
    "Показывает топ-10 криптовалют по капитализации: цену, изменение за 24 часа и капитализацию.\n\n"
    "📝 <b>Правила ввода</b>\n"
    "• Монету указывайте названием или тикером: <code>bitcoin</code>, <code>btc</code>, <code>ethereum</code>, <code>eth</code>.\n"
    "• Для конвертера название монеты или валюты пишите без пробелов.\n"
    "• Сумма должна быть положительным числом. Дробную часть разделяйте точкой или запятой.\n"
    "• В конвертере работают фиатные валюты, например USD, RUB, EUR, GBP, UAH, KZT, и криптовалюты.\n\n"
    "⚠️ Данные предоставляет CoinGecko. Бот не даёт инвестиционных рекомендаций."
)

PRICE_USAGE = (
    "ℹ️ Укажите монету после команды.\n"
    "Пример: <code>/price bitcoin</code>"
)

CONVERT_USAGE = (
    "ℹ️ Использование: <code>/convert &lt;сумма&gt; &lt;из&gt; &lt;в&gt;</code>\n\n"
    "Примеры:\n"
    "<code>/convert 0.5 btc usd</code>\n"
    "<code>/convert 1000 rub eth</code>"
)

INVALID_AMOUNT = (
    "❌ Некорректная сумма.\n"
    "Укажите положительное число, например: <code>0.5</code> или <code>1000</code>."
)

UNKNOWN_MESSAGE = (
    "🤔 <b>Не понял запрос</b>\n\n"
    "Используйте одну из команд:\n"
    "💰 /price &lt;монета&gt;\n"
    "🔄 /convert &lt;сумма&gt; &lt;из&gt; &lt;в&gt;\n"
    "🏆 /top\n"
    "ℹ️ /help"
)

UNEXPECTED_ERROR = "⚠️ Произошла непредвиденная ошибка. Попробуйте ещё раз позже."

MAX_AMOUNT = Decimal("1000000000000000")


def escape_html(value):
    return escape(str(value), quote=False)


def format_coin_label(name, symbol):
    clean_name = str(name)
    clean_symbol = str(symbol or "")
    if clean_symbol and clean_symbol.upper() != clean_name.strip().upper():
        return f"{escape_html(clean_name)} ({escape_html(clean_symbol)})"
    return escape_html(clean_name)


def format_number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "н/д"
    if not math.isfinite(number):
        return "н/д"
    if number == 0:
        return "0.00"
    absolute = abs(number)
    if absolute < 1e-14:
        return f"{number:.2e}"
    if absolute >= 1:
        decimals = 2
    else:
        decimals = min(14, max(2, -int(math.floor(math.log10(absolute))) + 3))
    formatted = f"{number:,.{decimals}f}"
    if absolute < 1:
        while decimals > 2 and formatted.endswith("0"):
            formatted = formatted[:-1]
            decimals -= 1
    return formatted


def format_usd(value):
    formatted = format_number(value)
    return "н/д" if formatted == "н/д" else f"${formatted}"


def format_rub(value):
    formatted = format_number(value)
    return "н/д" if formatted == "н/д" else f"{formatted} ₽"


def format_change(value):
    try:
        change = float(value)
    except (TypeError, ValueError):
        return "н/д"
    if not math.isfinite(change):
        return "н/д"
    rounded = round(change, 2)
    if rounded > 0:
        return f"🟢 +{rounded:.2f}%"
    if rounded < 0:
        return f"🔴 {rounded:.2f}%"
    return "⚪️ 0.00%"


def format_market_cap(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "н/д"
    if not math.isfinite(number) or number < 0:
        return "н/д"
    if number >= 1_000_000_000_000:
        return f"${number / 1_000_000_000_000:,.2f} трлн"
    if number >= 1_000_000_000:
        return f"${number / 1_000_000_000:,.2f} млрд"
    if number >= 1_000_000:
        return f"${number / 1_000_000:,.2f} млн"
    return f"${format_number(number)}"


def parse_amount(raw):
    normalized = raw.strip().replace(",", ".").replace(" ", "")
    try:
        amount = Decimal(normalized)
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT:
        return None
    return amount


@router.message(Command("start"))
async def start_command(message: Message) -> None:
    await message.answer(START_TEXT)


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.message(Command("price"))
async def price_command(message: Message, command: CommandObject) -> None:
    query = (command.args or "").strip()
    if not query:
        await message.answer(PRICE_USAGE)
        return
    try:
        coin = await get_coin_price(query)
    except CoinNotFoundError:
        await message.answer(
            f"❌ Монета «<b>{escape_html(query)}</b>» не найдена.\n"
            "Проверьте название или тикер и попробуйте снова."
        )
        return
    except CryptoAPIError as error:
        await message.answer(f"⚠️ {escape_html(error)}")
        return

    title = format_coin_label(coin["name"], coin["symbol"])
    text = (
        f"💰 <b>{title}</b>\n\n"
        f"Цена: <b>{format_usd(coin['usd'])}</b>\n"
        f"В рублях: <b>{format_rub(coin['rub'])}</b>\n"
        f"Изменение за 24ч: {format_change(coin['change_24h'])}\n"
        f"Капитализация: {format_market_cap(coin['market_cap'])}"
    )
    await message.answer(text)


@router.message(Command("convert"))
async def convert_command(message: Message, command: CommandObject) -> None:
    parts = (command.args or "").split()
    if len(parts) != 3:
        await message.answer(CONVERT_USAGE)
        return
    raw_amount, source_query, target_query = parts
    amount = parse_amount(raw_amount)
    if amount is None:
        await message.answer(INVALID_AMOUNT)
        return
    try:
        conversion = await convert_currency(amount, source_query, target_query)
    except CryptoAPIError as error:
        await message.answer(f"⚠️ {escape_html(error)}")
        return

    source_label = escape_html(conversion["source"]["label"])
    target_label = escape_html(conversion["target"]["label"])
    text = (
        "💱 <b>Конвертация</b>\n\n"
        f"<b>{format_number(conversion['amount'])} {source_label}</b> → "
        f"<b>{format_number(conversion['result'])} {target_label}</b>\n\n"
        f"Курс: 1 {source_label} = {format_number(conversion['rate'])} {target_label}"
    )
    await message.answer(text)


@router.message(Command("top"))
async def top_command(message: Message) -> None:
    try:
        coins = await get_top_coins()
    except CryptoAPIError as error:
        await message.answer(f"⚠️ {escape_html(error)}")
        return

    lines = []
    for coin in coins:
        label = format_coin_label(coin["name"], coin["symbol"])
        lines.append(
            f"{coin['rank']}. <b>{label}</b> — {format_usd(coin['price'])}\n"
            f"    24ч: {format_change(coin['change_24h'])} · Кап.: {format_market_cap(coin['market_cap'])}"
        )
    text = "🏆 <b>Топ-10 криптовалют по капитализации</b>\n\n" + "\n\n".join(lines)
    await message.answer(text)


@router.message()
async def unknown_message(message: Message) -> None:
    await message.answer(UNKNOWN_MESSAGE)


@router.errors()
async def error_handler(event: ErrorEvent) -> bool:
    logger.error("Необработанная ошибка при обработке обновления", exc_info=event.exception)
    update_event = event.update.event
    if isinstance(update_event, Message):
        with suppress(TelegramAPIError):
            await update_event.answer(UNEXPECTED_ERROR)
    return True
