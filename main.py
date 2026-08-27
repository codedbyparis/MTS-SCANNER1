from SmartApi import SmartConnect
import pyotp
from Config import *
import pandas as pd

# Login
obj = SmartConnect(api_key=API_KEY)

session = obj.generateSession(
    CLIENT_ID,
    PASSWORD,
    pyotp.TOTP(TOTP_SECRET).now()
)

print("✅ Login Successful")

# Get profile details
profile = obj.getProfile(session["data"]["refreshToken"])

print("\nClient Name:", profile["data"]["name"])

# Test Live Price
print("\nClient Name:", profile["data"]["name"])

stocks = {
    "SBIN": "3045",
    "RELIANCE": "2885",
    "INFY": "1594",
    "TCS": "11536",
    "ICICIBANK": "4963"
}

results = []

for symbol, token in stocks.items():

    try:
        data = obj.ltpData("NSE", symbol, token)

        ltp = data["data"]["ltp"]
        prev_close = data["data"]["close"]

        gap_percent = round(
            ((ltp - prev_close) / prev_close) * 100,
            2
        )

        print(
        f"{symbol} | Close={prev_close} | "
        f"LTP={ltp} | Gap={gap_percent}%"
        )

        results.append({
            "Stock": symbol,
            "Gap %": gap_percent
        })

    
    
    except Exception as e:
        print(symbol, e)

    print("\n===== MTS Scanner =====")

for stock in sorted(
    results,
    key=lambda x: x["Gap %"],
    reverse=True
):
    print(f'{stock["Stock"]} | {stock["Gap %"]}%')



df = pd.DataFrame(results)

if not df.empty:
    df = df.sort_values(
        by="Gap %",
        ascending=False
    )

    print("\n===== MTS Scanner =====")
    print(df)

    df.to_csv(
        "mts_results.csv",
        index=False
    )

    print("\nResults saved to mts_results.csv")

else:
    print("No stocks found")