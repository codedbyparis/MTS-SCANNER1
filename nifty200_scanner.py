"""Fast Nifty 200 MTS scanner.

Run this file at or after 09:25 IST.  It scans only current Nifty 200
constituents, so ETFs are not included.
"""

import csv
import io
import logging
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pyotp
import requests
import logzero
from SmartApi import SmartConnect

from Config import API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET


IST = ZoneInfo("Asia/Kolkata")
NIFTY_200_URLS = (
    "https://nsearchives.nseindia.com/content/indices/ind_nifty200list.csv",
    "https://archives.nseindia.com/content/indices/ind_nifty200list.csv",
    "https://www.niftyindices.com/IndexConstituent/ind_nifty200list.csv",
)
ANGEL_MASTER_URL = (
    "https://margincalculator.angelbroking.com/OpenAPI_File/files/"
    "OpenAPIScripMaster.json"
)
REQUESTS_PER_SECOND = 2.7  # Historical API limit is 3/s; leave a margin.
OUTPUT_FILE = "nifty200_mts_results.csv"
MAX_CANDLE_RETRIES = 2

# The SDK's default error logger can print request headers, including session
# credentials. Keep errors concise and do not expose tokens in the terminal.
logzero.loglevel(logging.CRITICAL)


def download_nifty200_symbols(session: requests.Session) -> set[str]:
    """Return the official, current Nifty 200 symbols."""
    errors = []
    for url in NIFTY_200_URLS:
        for attempt in range(1, 4):
            try:
                response = session.get(url, timeout=(10, 45))
                response.raise_for_status()
                rows = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")))
                symbols = {row["Symbol"].strip().upper() for row in rows if row.get("Symbol")}
                if len(symbols) >= 190:
                    return symbols
                errors.append(f"{url}: received only {len(symbols)} symbols")
            except requests.RequestException as error:
                errors.append(f"{url}: {error}")
            time.sleep(attempt)
    raise RuntimeError("Could not download the Nifty 200 list. " + " | ".join(errors))


def download_angel_nse_equities(session: requests.Session) -> dict[str, dict]:
    """Map an NSE ticker (for example, TCS) to its Angel One master record."""
    response = session.get(ANGEL_MASTER_URL, timeout=30)
    response.raise_for_status()
    records = response.json()

    equities = {}
    for record in records:
        symbol = record.get("symbol", "")
        if record.get("exch_seg") == "NSE" and symbol.endswith("-EQ"):
            equities[symbol.removesuffix("-EQ").upper()] = record
    return equities


def last_calendar_trading_day(now: datetime) -> datetime:
    """Weekend-aware prior date. Update this if scanning immediately after an NSE holiday."""
    day = now - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def candle_parts(candle: list) -> tuple[str, str]:
    """Extract YYYY-MM-DD and HH:MM from Angel's candle timestamp."""
    timestamp = str(candle[0])
    return timestamp[:10], timestamp[11:16]


def get_candles_with_retry(obj: SmartConnect, params: dict) -> list:
    """Retry a transient SmartAPI timeout without printing request credentials."""
    last_error = None
    for attempt in range(MAX_CANDLE_RETRIES + 1):
        try:
            response = obj.getCandleData(params)
            if response.get("status") is False:
                raise RuntimeError(response.get("message", "SmartAPI rejected the candle request"))
            return response.get("data") or []
        except Exception as error:
            last_error = error
            if attempt < MAX_CANDLE_RETRIES:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Candle request failed after {MAX_CANDLE_RETRIES + 1} attempts: {type(last_error).__name__}")


def check_mts(obj: SmartConnect, stock: dict, today: datetime, previous_day: datetime):
    """Use one historical-data request to calculate the complete MTS condition."""
    params = {
        "exchange": "NSE",
        "symboltoken": stock["token"],
        "interval": "FIVE_MINUTE",
        "fromdate": previous_day.strftime("%Y-%m-%d") + " 09:15",
        "todate": today.strftime("%Y-%m-%d") + " 09:25",
    }
    candles = get_candles_with_retry(obj, params)
    if not candles:
        return None

    previous_date = previous_day.strftime("%Y-%m-%d")
    today_date = today.strftime("%Y-%m-%d")
    yesterday_candles = [c for c in candles if candle_parts(c)[0] == previous_date]
    today_candles = {candle_parts(c)[1]: c for c in candles if candle_parts(c)[0] == today_date}

    first = today_candles.get("09:15")
    second = today_candles.get("09:20")
    if not yesterday_candles or not first or not second:
        return None

    yesterday_high = max(candle[2] for candle in yesterday_candles)
    open_915, low_915, close_915 = first[1], first[3], first[4]
    close_920 = second[4]
    selected = (
    open_915 < yesterday_high
    and close_915 > yesterday_high
    and close_920 > open_915
    and close_920 > yesterday_high
)

    return {
        "Stock": stock["symbol"],
        "Yesterday High": round(yesterday_high, 2),
        "9:15-9:20 Open": round(open_915, 2),
        "9:15-9:20 Close": round(close_915, 2),
        "9:20-9:25 Close": round(close_920, 2),
        "Entry": round(close_920, 2),
        "SL": round(low_915, 2),
        "Selected": selected,
    }


def main():
    now = datetime.now(IST)
    if now.time() < datetime.strptime("09:25", "%H:%M").time():
        raise SystemExit("Run at or after 09:25 IST: the 09:20 candle is not complete yet.")

    http = requests.Session()
    http.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
        "Accept": "text/csv,text/plain,*/*",
    })
    nifty_symbols = download_nifty200_symbols(http)
    angel_equities = download_angel_nse_equities(http)
    stocks = [angel_equities[symbol] for symbol in sorted(nifty_symbols) if symbol in angel_equities]
    missing = sorted(nifty_symbols - angel_equities.keys())
    if len(stocks) < 190:
        raise RuntimeError(f"Only {len(stocks)} Nifty 200 symbols could be mapped to Angel tokens.")

    if missing:
        print("Skipped symbols with no Angel NSE-EQ token:", ", ".join(missing))
    print(f"Nifty 200 company equities to scan: {len(stocks)}")

    obj = SmartConnect(api_key=API_KEY)
    obj.generateSession(CLIENT_ID, PASSWORD, pyotp.TOTP(TOTP_SECRET).now())
    print("Login successful")

    previous_day = last_calendar_trading_day(now)
    results = []
    failures = []
    next_request_at = time.monotonic()
    started = time.monotonic()

    for position, stock in enumerate(stocks, start=1):
        wait = next_request_at - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        next_request_at = time.monotonic() + (1 / REQUESTS_PER_SECOND)

        try:
            result = check_mts(obj, stock, now, previous_day)
            if result and result["Selected"]:
                results.append(result)
            print(f"{position}/{len(stocks)}  {stock['symbol']}")
        except Exception as error:
            failures.append(stock["symbol"])
            print(f"{position}/{len(stocks)}  {stock['symbol']}  ERROR: request failed after retries")

    print("\n===== NIFTY 200 MTS PICKS =====")
    for stock in results:
        print(
            f"{stock['Stock']:<20} ENTRY: {stock['Entry']:<10} "
            f"SL: {stock['SL']:<10} YH: {stock['Yesterday High']}"
        )

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(results[0]) if results else [
            "Stock", "Yesterday High", "9:15-9:20 Open", "9:15-9:20 Close",
            "9:20-9:25 Close", "Entry", "SL", "Selected",
        ])
        writer.writeheader()
        writer.writerows(results)

    print(f"\nSaved {len(results)} picks to {OUTPUT_FILE}")
    print(f"Completed in {time.monotonic() - started:.1f} seconds")
    if failures:
        print(f"{len(failures)} symbols had API errors; rerun them separately if needed.")


if __name__ == "__main__":
    main()
