"""Fast all-company MTS scanner. Run at or after 09:25 IST."""
"""RUN THIS IN MORNING :9:25"""


import csv
import time
from datetime import datetime

from all_stocks_common import (CACHE_FILE, HISTORICAL_INTERVAL_SECONDS, IST, cache_load,
    candles_with_retry, company_equities, login, number, quote_batches)

now = datetime.now(IST)
if now.weekday() >= 5 or (now.hour, now.minute) < (9, 25):
    raise SystemExit("Run on a trading day at or after 09:25 IST.")

today = now.strftime("%Y-%m-%d")
cache = cache_load(today)
stocks = company_equities()
obj = login()
quotes = quote_batches(obj, stocks)

candidates = []
for stock in stocks:
    yesterday_high = cache["highs"].get(stock["symbol"])
    quote = quotes.get(str(stock["token"]))
    if not yesterday_high or not quote:
        continue
    open_price = number(quote.get("open"))
    ltp = number(quote.get("ltp"))
    if open_price and ltp and open_price < yesterday_high < ltp:
        candidates.append((stock, yesterday_high))

print(f"Using cached highs from {cache['market_date']}. Live prefilter: {len(candidates)} candidates.")
results = []
for position, (stock, yesterday_high) in enumerate(candidates, start=1):
    candles = candles_with_retry(obj, stock, cache["market_date"], today)
    first = second = None
    for candle in candles:
        stamp = str(candle[0])
        if stamp[:10] == today and stamp[11:16] == "09:15": first = candle
        if stamp[:10] == today and stamp[11:16] == "09:20": second = candle
    if first and second:
        open_915, close_915, low_915, close_920 = first[1], first[4], first[3], second[4]
        selected = (open_915 < yesterday_high and close_915 > yesterday_high
                    and close_920 > open_915 and close_920 > yesterday_high)
        if selected:
            results.append({"Stock": stock["symbol"], "Yesterday High": yesterday_high,
                            "Entry": close_920, "SL": low_915})
    print(f"Confirming {position}/{len(candidates)}: {stock['symbol']}")
    time.sleep(HISTORICAL_INTERVAL_SECONDS)

with open("fast_all_stocks_results.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(file, fieldnames=["Stock", "Yesterday High", "Entry", "SL"])
    writer.writeheader(); writer.writerows(results)
print("\n===== FAST ALL-STOCKS MTS PICKS =====")
for row in results: print(f"{row['Stock']:<20} ENTRY: {row['Entry']:<10} SL: {row['SL']:<10} YH: {row['Yesterday High']}")
print(f"Saved {len(results)} picks to fast_all_stocks_results.csv")
