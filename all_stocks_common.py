"""Shared helpers for the after-close cache and fast morning scanner."""




import json
import logging
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import logzero
import pyotp
import requests
from SmartApi import SmartConnect

from Config import API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET

IST = ZoneInfo("Asia/Kolkata")
MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
CACHE_FILE = Path("nse_previous_highs.json")
QUOTE_BATCH_SIZE = 50
QUOTE_INTERVAL_SECONDS = 1.05
HISTORICAL_INTERVAL_SECONDS = 0.38
ETF_WORDS = ("ETF", "BEES", "IETF", "NETF", "NIFTY", "SENSEX", "GOLDSILVER")

# Prevent the SDK from writing request headers (which contain credentials) to console.
logzero.loglevel(logging.CRITICAL)


def login():
    obj = SmartConnect(api_key=API_KEY, timeout=10)
    # SmartConnect resets logzero's level during construction.
    logzero.loglevel(logging.CRITICAL)
    session = obj.generateSession(CLIENT_ID, PASSWORD, pyotp.TOTP(TOTP_SECRET).now())
    if not session.get("status", True):
        raise RuntimeError("SmartAPI login failed")
    return obj


def company_equities():
    records = requests.get(MASTER_URL, timeout=45).json()
    result = []
    for item in records:
        symbol = item.get("symbol", "")
        instrument = item.get("instrumenttype", item.get("instrumentType", "")).upper()
        name = item.get("name", "").upper()
        text = f"{symbol} {name} {instrument}".upper()
        if (
            item.get("exch_seg") == "NSE"
            and symbol.endswith("-EQ")
            and instrument not in {"ETF", "MF", "INDEX"}
            and not any(word in text for word in ETF_WORDS)
        ):
            result.append(item)
    if len(result) < 1500:
        raise RuntimeError(f"Only {len(result)} company equities were found; master download may be invalid.")
    return result


def chunks(items, size):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def quote_batches(obj, stocks):
    """Fetch FULL quotes in batches of 50, respecting the 1 request/sec limit."""
    quotes = {}
    for number, batch in enumerate(chunks(stocks, QUOTE_BATCH_SIZE), start=1):
        tokens = [str(item["token"]) for item in batch]
        for attempt in range(3):
            try:
                response = obj.getMarketData("FULL", {"NSE": tokens})
                if response.get("status") is False:
                    raise RuntimeError(response.get("message", "Market-data request rejected"))
                fetched = (response.get("data") or {}).get("fetched") or []
                for quote in fetched:
                    token = str(quote.get("symbolToken", quote.get("symboltoken", "")))
                    quotes[token] = quote
                break
            except Exception:
                if attempt == 2:
                    print(f"Quote batch {number} failed after retries.")
                else:
                    time.sleep(1.5 * (attempt + 1))
        print(f"Quote batch {number}")
        time.sleep(QUOTE_INTERVAL_SECONDS)
    return quotes


def number(value):
    return float(value) if value is not None else None


def cache_write(stocks, quotes, cache_date):
    highs = {}
    by_token = {str(stock["token"]): stock for stock in stocks}
    for token, quote in quotes.items():
        high = number(quote.get("high", quote.get("dayHigh")))
        stock = by_token.get(token)
        if stock and high and high > 0:
            highs[stock["symbol"]] = high
    if len(highs) < len(stocks) * 0.90:
        raise RuntimeError(f"Only {len(highs)} of {len(stocks)} highs were received; cache was not replaced.")
    CACHE_FILE.write_text(json.dumps({"market_date": cache_date, "highs": highs}, indent=2), encoding="utf-8")
    return len(highs)


def cache_load(today):
    if not CACHE_FILE.exists():
        raise RuntimeError("No cache found. Run save_daily_highs.py after the prior market close.")
    cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    if cache.get("market_date") >= today:
        raise RuntimeError("Cache is not from a previous trading day; it will not be used.")
    return cache


def candles_with_retry(obj, stock, previous_date, today):
    params = {"exchange": "NSE", "symboltoken": stock["token"], "interval": "FIVE_MINUTE",
              "fromdate": f"{previous_date} 09:15", "todate": f"{today} 09:25"}
    for attempt in range(3):
        try:
            data = obj.getCandleData(params)
            if data.get("status") is False:
                raise RuntimeError(data.get("message", "Historical-data request rejected"))
            return data.get("data") or []
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return []
