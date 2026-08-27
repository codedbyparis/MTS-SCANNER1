from SmartApi import SmartConnect
import pyotp
import requests
from datetime import datetime, timedelta
from Config import *
import time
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
# FUNCTIONS
# -------------------------

def get_last_trading_day():

    today = datetime.now()

    if today.weekday() == 0:      # Monday
        return today - timedelta(days=3)

    elif today.weekday() == 6:    # Sunday
        return today - timedelta(days=2)

    elif today.weekday() == 5:    # Saturday
        return today - timedelta(days=1)

    else:
        return today - timedelta(days=1)


def mts_check(symbol, token):

    today = datetime.now()
    yesterday = get_last_trading_day()

    # -------------------
    # Yesterday Data
    # -------------------

    yesterday_params = {
        "exchange": "NSE",
        "symboltoken": token,
        "interval": "FIVE_MINUTE",
        "fromdate": yesterday.strftime("%Y-%m-%d") + " 09:15",
        "todate": yesterday.strftime("%Y-%m-%d") + " 15:30"
    }

    yesterday_data = obj.getCandleData(yesterday_params)

    if not yesterday_data.get("data"):
        return None

    yesterday_high = max(
        candle[2] for candle in yesterday_data["data"]
    )

    # -------------------
    # Today's first 2 candles
    # -------------------

    today_params = {
        "exchange": "NSE",
        "symboltoken": token,
        "interval": "FIVE_MINUTE",
        "fromdate": today.strftime("%Y-%m-%d") + " 09:15",
        "todate": today.strftime("%Y-%m-%d") + " 09:25"
    }

    today_data = obj.getCandleData(today_params)

    if not today_data.get("data"):
        return None

    candles = today_data["data"]

    if len(candles) < 2:
        return None

    first_candle = candles[0]    # 9:15-9:20
    second_candle = candles[1]   # 9:20-9:25
    open_915 = first_candle[1]
    high_915 = first_candle[2]
    low_915 = first_candle[3]
    close_915 = first_candle[4]

    close_920 = second_candle[4]

    selected = (
        open_915 < yesterday_high
        and close_915 > yesterday_high
        and close_920 > open_915
        and close_920 > yesterday_high
    )
    
    print(
    symbol,
    "YH=", yesterday_high,
    "OPEN=", open_915,
    "CLOSE1=", close_915,
    "CLOSE2=", close_920,
    "SELECTED=", selected
)

    return {
    "Stock": symbol,
    "Yesterday High": round(yesterday_high, 2),
    "9:15-9:20 Open": round(open_915, 2),
    "9:15-9:20 Close": round(close_915, 2),
    "9:20-9:25 Close": round(close_920, 2),
    "Entry": round(close_920, 2),
    "SL": round(low_915, 2),
    "Selected": selected
}   

# -------------------------
# SCAN STOCKS
# -------------------------



start = time.time()

results = []

total = len(nse_stocks)



for i, stock in enumerate(nse_stocks[1:100], start=1):

    print(f"Scanning {i}/50 : {stock['symbol']}")
    try:

        symbol = stock["symbol"]
        token = stock["token"]

        result = mts_check(symbol, token)
        time.sleep(0.3)

        if result and result["Selected"]:
          results.append(result)

    except Exception as e:
        print(f"Error in {symbol}: {e}")
        continue
 

print("\n===== MTS PICKS =====\n")

for stock in results:

    print(
        f'{stock["Stock"]:<20} '
        f'ENTRY: {stock["Entry"]:<10} '
        f'SL: {stock["SL"]:<10} '
        f'YH: {stock["Yesterday High"]}'
    )

# scanner code

end = time.time()

print(f"\nTime Taken: {round(end-start,2)} seconds") 