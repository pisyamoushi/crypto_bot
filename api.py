import asyncio
import time
from decimal import Decimal

import aiohttp

COINGECKO_URL = "https://api.coingecko.com/api/v3"
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)
REQUEST_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "CryptoPriceBot/1.0",
}
CACHE_TTL_SECONDS = 60
CACHE_LIMIT = 256
_cache = {}

FIAT_CURRENCIES = {
    "aed", "amd", "ars", "aud", "azn", "bdt", "bgn", "bhd", "bmd", "byn",
    "brl", "cad", "chf", "clp", "cny", "cop", "czk", "dkk", "egp", "eur",
    "gbp", "gel", "ghs", "hkd", "hrk", "huf", "idr", "ils", "inr", "isk",
    "jod", "jpy", "kes", "kgs", "krw", "kwd", "kzt", "lkr", "mdl", "mmk",
    "mxn", "myr", "ngn", "nok", "nzd", "omr", "pen", "php", "pkr", "pln",
    "qar", "ron", "rsd", "rub", "sar", "sek", "sgd", "thb", "tjs", "tmt",
    "try", "twd", "uah", "usd", "uzs", "vef", "vnd", "xag", "xau", "xdr",
    "zar",
}

FIAT_ALIASES = {
    "$": "usd",
    "бакс": "usd",
    "баксы": "usd",
    "доллар": "usd",
    "долларов": "usd",
    "доллары": "usd",
    "руб": "rub",
    "рублей": "rub",
    "рубли": "rub",
    "рубль": "rub",
    "₽": "rub",
    "€": "eur",
    "евро": "eur",
    "грн": "uah",
    "гривен": "uah",
    "гривна": "uah",
    "гривны": "uah",
    "тенге": "kzt",
    "£": "gbp",
    "фунт": "gbp",
    "фунтов": "gbp",
    "фунты": "gbp",
}


POPULAR_COINS = {
    "bitcoin": ("Bitcoin", "BTC"),
    "ethereum": ("Ethereum", "ETH"),
    "tether": ("Tether", "USDT"),
    "ripple": ("XRP", "XRP"),
    "binancecoin": ("BNB", "BNB"),
    "solana": ("Solana", "SOL"),
    "usd-coin": ("USD Coin", "USDC"),
    "tron": ("TRON", "TRX"),
    "dogecoin": ("Dogecoin", "DOGE"),
    "cardano": ("Cardano", "ADA"),
    "the-open-network": ("Toncoin", "TON"),
    "avalanche-2": ("Avalanche", "AVAX"),
    "chainlink": ("Chainlink", "LINK"),
    "polkadot": ("Polkadot", "DOT"),
    "bitcoin-cash": ("Bitcoin Cash", "BCH"),
    "litecoin": ("Litecoin", "LTC"),
    "shiba-inu": ("Shiba Inu", "SHIB"),
    "stellar": ("Stellar", "XLM"),
    "monero": ("Monero", "XMR"),
    "uniswap": ("Uniswap", "UNI"),
    "dai": ("Dai", "DAI"),
    "wrapped-bitcoin": ("Wrapped Bitcoin", "WBTC"),
    "pepe": ("Pepe", "PEPE"),
    "sui": ("Sui", "SUI"),
    "hedera-hashgraph": ("Hedera", "HBAR"),
    "aptos": ("Aptos", "APT"),
    "near": ("NEAR Protocol", "NEAR"),
    "cosmos": ("Cosmos Hub", "ATOM"),
    "hyperliquid": ("Hyperliquid", "HYPE"),
    "bittensor": ("Bittensor", "TAO"),
}

POPULAR_ALIASES = {
    "btc": "bitcoin",
    "eth": "ethereum",
    "usdt": "tether",
    "xrp": "ripple",
    "bnb": "binancecoin",
    "sol": "solana",
    "usdc": "usd-coin",
    "trx": "tron",
    "doge": "dogecoin",
    "ada": "cardano",
    "ton": "the-open-network",
    "avax": "avalanche-2",
    "link": "chainlink",
    "dot": "polkadot",
    "bch": "bitcoin-cash",
    "ltc": "litecoin",
    "shib": "shiba-inu",
    "xlm": "stellar",
    "xmr": "monero",
    "uni": "uniswap",
    "wbtc": "wrapped-bitcoin",
    "hbar": "hedera-hashgraph",
    "near": "near",
    "atom": "cosmos",
    "hype": "hyperliquid",
    "tao": "bittensor",
    "toncoin": "the-open-network",
    "avalanche": "avalanche-2",
    "binance coin": "binancecoin",
    "shiba inu": "shiba-inu",
    "bitcoin cash": "bitcoin-cash",
    "wrapped bitcoin": "wrapped-bitcoin",
    "usd coin": "usd-coin",
    "near protocol": "near",
    "cosmos hub": "cosmos",
}


class CryptoAPIError(Exception):
    default_message = "Не удалось получить данные от CoinGecko. Попробуйте позже."

    def __init__(self, message=None):
        super().__init__(message or self.default_message)


class CoinNotFoundError(CryptoAPIError):
    default_message = "Монета не найдена. Проверьте название или тикер."


async def _fetch(path, params):
    try:
        async with aiohttp.ClientSession(
            timeout=REQUEST_TIMEOUT,
            headers=REQUEST_HEADERS,
        ) as session:
            async with session.get(f"{COINGECKO_URL}{path}", params=params) as response:
                if response.status == 429:
                    raise CryptoAPIError(
                        "CoinGecko временно ограничил частоту запросов. Подождите минуту и повторите попытку."
                    )
                if response.status != 200:
                    raise CryptoAPIError(
                        f"Сервис CoinGecko вернул ошибку {response.status}. Попробуйте позже."
                    )
                return await response.json(content_type=None)
    except asyncio.TimeoutError as error:
        raise CryptoAPIError(
            "CoinGecko не ответил вовремя. Проверьте интернет и повторите попытку."
        ) from error
    except aiohttp.ClientError as error:
        raise CryptoAPIError(
            "Не удалось подключиться к CoinGecko. Проверьте интернет и повторите попытку."
        ) from error
    except ValueError as error:
        raise CryptoAPIError(
            "CoinGecko вернул некорректный ответ. Попробуйте позже."
        ) from error


async def _request(path, params):
    cache_key = (path, tuple(sorted(params.items())))
    cached = _cache.get(cache_key)
    now = time.monotonic()
    if cached and cached[0] > now:
        return cached[1]
    data = await _fetch(path, params)
    if len(_cache) >= CACHE_LIMIT:
        _cache.clear()
    _cache[cache_key] = (time.monotonic() + CACHE_TTL_SECONDS, data)
    return data


def _normalize(value):
    return " ".join(value.strip().lower().split())


def _coin_sort_key(coin, query):
    coin_id = str(coin.get("id") or "").lower()
    symbol = str(coin.get("symbol") or "").lower()
    name = str(coin.get("name") or "").lower()
    exact_match = 0 if query in (coin_id, symbol, name) else 1
    rank = coin.get("market_cap_rank")
    return (exact_match, rank if isinstance(rank, (int, float)) else float("inf"))


async def _find_coin(query):
    normalized = _normalize(query)
    if not normalized:
        raise CoinNotFoundError
    canonical_id = POPULAR_ALIASES.get(normalized, normalized)
    if canonical_id in POPULAR_COINS:
        name, symbol = POPULAR_COINS[canonical_id]
        return {
            "id": canonical_id,
            "name": name,
            "symbol": symbol,
            "market_cap_rank": None,
        }
    data = await _request("/search", {"query": normalized})
    coins = data.get("coins") if isinstance(data, dict) else None
    candidates = [
        coin
        for coin in (coins or [])
        if isinstance(coin, dict) and coin.get("id")
    ]
    if not candidates:
        raise CoinNotFoundError
    return min(candidates, key=lambda coin: _coin_sort_key(coin, normalized))


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


async def get_coin_price(query):
    coin = await _find_coin(query)
    coin_id = coin["id"]
    data = await _request(
        "/simple/price",
        {
            "ids": coin_id,
            "vs_currencies": "usd,rub",
            "include_24hr_change": "true",
            "include_market_cap": "true",
        },
    )
    prices = data.get(coin_id) if isinstance(data, dict) else None
    if not isinstance(prices, dict) or not _is_number(prices.get("usd")) or not _is_number(prices.get("rub")):
        raise CryptoAPIError("Не удалось получить цену монеты. Попробуйте позже.")
    return {
        "id": coin_id,
        "name": coin.get("name") or coin_id,
        "symbol": str(coin.get("symbol") or "").upper(),
        "usd": prices["usd"],
        "rub": prices["rub"],
        "change_24h": prices.get("usd_24h_change"),
        "market_cap": prices.get("usd_market_cap"),
    }


def _extract_price(data, coin_id, currency):
    if not isinstance(data, dict):
        raise CryptoAPIError("Не удалось получить курс валюты. Попробуйте позже.")
    prices = data.get(coin_id)
    price = prices.get(currency) if isinstance(prices, dict) else None
    if not _is_number(price) or price <= 0:
        raise CryptoAPIError(
            "Курс для выбранной валюты недоступен. Проверьте код валюты и повторите попытку."
        )
    return Decimal(str(price))


async def _resolve_currency(value):
    normalized = _normalize(value)
    fiat_code = FIAT_ALIASES.get(normalized, normalized)
    if fiat_code in FIAT_CURRENCIES:
        code = fiat_code.upper()
        return {"kind": "fiat", "code": fiat_code, "name": code, "label": code}
    try:
        coin = await _find_coin(normalized)
    except CoinNotFoundError as error:
        raise CoinNotFoundError(
            f"Валюта «{value.strip()}» не найдена. Проверьте название или код."
        ) from error
    symbol = str(coin.get("symbol") or "").upper()
    name = str(coin.get("name") or coin["id"])
    return {
        "kind": "crypto",
        "id": coin["id"],
        "code": symbol,
        "name": name,
        "label": symbol or name,
    }


async def convert_currency(amount, source, target):
    source_currency = await _resolve_currency(source)
    target_currency = await _resolve_currency(target)
    source_kind = source_currency["kind"]
    target_kind = target_currency["kind"]
    same_fiat = source_kind == target_kind == "fiat" and source_currency["code"] == target_currency["code"]
    same_crypto = source_kind == target_kind == "crypto" and source_currency["id"] == target_currency["id"]

    if same_fiat or same_crypto:
        rate = Decimal("1")
    elif source_kind == "crypto" and target_kind == "fiat":
        currency = target_currency["code"].lower()
        data = await _request(
            "/simple/price",
            {"ids": source_currency["id"], "vs_currencies": currency},
        )
        rate = _extract_price(data, source_currency["id"], currency)
    elif source_kind == "fiat" and target_kind == "crypto":
        currency = source_currency["code"].lower()
        data = await _request(
            "/simple/price",
            {"ids": target_currency["id"], "vs_currencies": currency},
        )
        target_price = _extract_price(data, target_currency["id"], currency)
        rate = Decimal("1") / target_price
    elif source_kind == "crypto" and target_kind == "crypto":
        data = await _request(
            "/simple/price",
            {"ids": f"{source_currency['id']},{target_currency['id']}", "vs_currencies": "usd"},
        )
        source_price = _extract_price(data, source_currency["id"], "usd")
        target_price = _extract_price(data, target_currency["id"], "usd")
        rate = source_price / target_price
    else:
        source_code = source_currency["code"].lower()
        target_code = target_currency["code"].lower()
        data = await _request(
            "/simple/price",
            {"ids": "bitcoin", "vs_currencies": f"{source_code},{target_code}"},
        )
        source_rate = _extract_price(data, "bitcoin", source_code)
        target_rate = _extract_price(data, "bitcoin", target_code)
        rate = target_rate / source_rate

    return {
        "amount": amount,
        "source": source_currency,
        "target": target_currency,
        "rate": rate,
        "result": amount * rate,
    }


async def get_top_coins(limit=10):
    data = await _request(
        "/coins/markets",
        {
            "vs_currency": "usd",
            "order": "market_cap_desc",
            "per_page": str(limit),
            "page": "1",
            "sparkline": "false",
            "price_change_percentage": "24h",
        },
    )
    if not isinstance(data, list):
        raise CryptoAPIError("Не удалось загрузить список монет. Попробуйте позже.")
    coins = [
        {
            "rank": coin.get("market_cap_rank") or position,
            "name": coin.get("name") or coin.get("id") or "Без названия",
            "symbol": str(coin.get("symbol") or "").upper(),
            "price": coin.get("current_price"),
            "change_24h": coin.get("price_change_percentage_24h"),
            "market_cap": coin.get("market_cap"),
        }
        for position, coin in enumerate(data[:limit], start=1)
        if isinstance(coin, dict)
    ]
    if not coins:
        raise CryptoAPIError("Не удалось загрузить список монет. Попробуйте позже.")
    return coins
