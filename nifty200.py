## RUN THIS AT 9:25
from SmartApi import SmartConnect
import pyotp
import requests
from datetime import datetime, timedelta
from Config import *
import pandas as pd
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

# -------------------------
# LOGIN
# -------------------------

obj = SmartConnect(api_key=API_KEY)

session = obj.generateSession(
    CLIENT_ID,
    PASSWORD,
    pyotp.TOTP(TOTP_SECRET).now()
)
print("✅ Login Successful")

# -------------------------
# GET ALL NSE STOCKS
# -------------------------

url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
data = requests.get(url).json()

nse_stocks = [
    stock for stock in data
    if stock["exch_seg"] == "NSE"
    and stock["symbol"].endswith("-EQ")
]
print("Total NSE Stocks:", len(nse_stocks))

# -------------------------
# FILTER TO NIFTY 200
# -------------------------

nifty_df = pd.read_csv("nifty200.csv", encoding="utf-8-sig")
nifty_df.columns = nifty_df.columns.str.strip()

symbol_col = next(c for c in nifty_df.columns if c.upper() == "SYMBOL")

nifty_symbols = set(
    nifty_df[symbol_col]
    .astype(str)
    .str.strip()
)
nifty_symbols.discard("NIFTY 200")

nse_stocks = [
    stock for stock in nse_stocks
    if stock["symbol"].replace("-EQ", "") in nifty_symbols
]
print("Nifty 200 Stocks:", len(nse_stocks))

# -------------------------
# LOAD CACHE
# -------------------------

cache_df = pd.read_csv("mts_cache.csv")
cache = {}
for _, row in cache_df.iterrows():
    cache[row["Symbol"]] = {
        "YesterdayHigh": row["YesterdayHigh"],
        "AvgVolume":     row["AvgVolume"]
    }
print(f"Cache Loaded: {len(cache)} stocks")

# -------------------------
# SAFE CANDLE CALL  (defined once)
# -------------------------

def is_rate_limited(response):
    """Returns True if the response signals a rate limit."""
    if response is None:
        return True
    if isinstance(response, dict):
        if response.get("errorcode") == "AB1021":
            return True
        msg = str(response.get("message", "")).lower()
        if "too many" in msg or "rate" in msg or "access" in msg:
            return True
        if response.get("status") is False and response.get("data") is None:
            return True
    return False

def safe_candle_call(params, symbol="?", max_retries=5):
    for attempt in range(max_retries):
        try:
            response = obj.getCandleData(params)
        except Exception as e:
            err = str(e).lower()
            if any(k in err for k in ("rate", "access", "too many", "json")):
                response = None          # treat as rate limit
            else:
                print(f"  ❌ API error [{symbol}]: {e}")
                return None

        if is_rate_limited(response):
            wait = (2 ** attempt) + 0.5
            print(f"  ⚠️  Rate limited [{symbol}] attempt {attempt+1}/{max_retries}. "
                  f"Waiting {wait:.1f}s...")
            time.sleep(wait)
            continue

        return response   # success

    print(f"  ❌ Gave up on {symbol} after {max_retries} retries.")
    return None

# -------------------------
# LAST TRADING DAY
# -------------------------

def get_last_trading_day():
    today = datetime.now()
    weekday = today.weekday()
    if weekday == 0:
        return today - timedelta(days=3)
    elif weekday == 6:
        return today - timedelta(days=2)
    elif weekday == 5:
        return today - timedelta(days=1)
    else:
        return today - timedelta(days=1)

# -------------------------
# MTS CHECK
# -------------------------

def mts_check(symbol, token):
    today = datetime.now()

    # Pull from cache — skip API call for yesterday data
    cached = cache.get(symbol)
    if not cached:
        return None

    yesterday_high = cached["YesterdayHigh"]
    avg_volume     = cached["AvgVolume"]

    # Today's first 2 candles (9:15–9:25)
    today_data = safe_candle_call({
        "exchange":    "NSE",
        "symboltoken": token,
        "interval":    "FIVE_MINUTE",
        "fromdate":    today.strftime("%Y-%m-%d") + " 09:15",
        "todate":      today.strftime("%Y-%m-%d") + " 09:25"
    }, symbol)

    if not today_data or not today_data.get("data"):
        return None

    candles = today_data["data"]
    if len(candles) < 2:
        return None

    first_candle  = candles[0]   # 9:15–9:20
    second_candle = candles[1]   # 9:20–9:25

    open_915   = first_candle[1]
    high_915   = first_candle[2]
    low_915    = first_candle[3]
    close_915  = first_candle[4]
    volume_915 = first_candle[5]

    close_920 = second_candle[4]

    selected = (
        open_915  < yesterday_high
        and close_915 > yesterday_high
        and close_920 > open_915
    )

    return {
        "Stock":            symbol,
        "Yesterday High":   round(yesterday_high, 2),
        "9:15-9:20 Open":   round(open_915,  2),
        "9:15-9:20 High":   round(high_915,  2),
        "9:15-9:20 Close":  round(close_915, 2),
        "9:20-9:25 Close":  round(close_920, 2),
        "Entry":            round(close_920, 2),
        "SL":               round(low_915,   2),
        "Avg Vol (last 20)": round(avg_volume, 0),
        "9:15 Volume":      volume_915,
        "Selected":         selected
    }

# -------------------------
# THREAD WORKER
# -------------------------

def process_stock(stock):
    try:
        symbol = stock["symbol"]
        token  = stock["token"]
        return mts_check(symbol, token)
    except Exception as e:
        print(f"  ❌ Unexpected error [{stock['symbol']}]: {e}")
        return None

# -------------------------
# WAIT UNTIL 9:26 AM
# -------------------------

now    = datetime.now()
target = now.replace(hour=9, minute=26, second=0, microsecond=0)
if now < target:
    wait_seconds = (target - now).total_seconds()
    print(f"⏳ Waiting until 9:26 AM... ({int(wait_seconds)}s)")
    time.sleep(wait_seconds)
print("🚀 Starting scan...")

# -------------------------
# SCAN WITH THREADPOOL
# -------------------------

start   = time.time()
results = []
total   = len(nse_stocks)

MAX_WORKERS = 2   # keep low to avoid rate limits

with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:

    futures = {
        executor.submit(process_stock, stock): stock["symbol"]
        for stock in nse_stocks
    }

    completed = 0

    for future in as_completed(futures):           # ← fixed: result inside loop only
        completed += 1
        symbol = futures[future]

        if completed % 20 == 0:
            print(f"  Processed {completed}/{total} stocks...")

        try:
            result = future.result()
        except Exception as e:
            print(f"  ❌ Future error [{symbol}]: {e}")
            continue

        if result and result["Selected"]:
            results.append(result)

# -------------------------
# DEDUPLICATE RESULTS
# -------------------------

seen    = set()
unique  = []
for r in results:
    if r["Stock"] not in seen:
        seen.add(r["Stock"])
        unique.append(r)
results = unique

# -------------------------
# PRINT RESULTS
# -------------------------

print("\n" + "=" * 80)
print("                         MTS PICKS")
print("=" * 80)

if not results:
    print("No stocks matched the MTS criteria today.")
else:
    print(
        f"{'Stock':<20} {'Entry':<12} {'SL':<12} "
        f"{'Yest High':<12} {'Vol 9:15':<14} {'Avg Vol'}"
    )
    print("-" * 80)
    for stock in results:
        print(
            f'{stock["Stock"]:<20} '
            f'{stock["Entry"]:<12} '
            f'{stock["SL"]:<12} '
            f'{stock["Yesterday High"]:<12} '
            f'{stock["9:15 Volume"]:<14} '
            f'{stock["Avg Vol (last 20)"]}'
        )

end = time.time()
print(f"\n⏱  Time Taken : {round(end - start, 2)} seconds")
print(f"📊 Scanned: {total} | Selected: {len(results)}")
