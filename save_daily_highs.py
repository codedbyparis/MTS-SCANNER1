"""Run after 3:31 pm IST on each trading day to prepare tomorrow's cache."""



from datetime import datetime
from all_stocks_common import IST, cache_write, company_equities, login, quote_batches

now = datetime.now(IST)
if now.weekday() >= 5:
    raise SystemExit("Weekend: the existing cache was left unchanged.")
if now.hour < 15 or (now.hour == 15 and now.minute < 31):
    raise SystemExit("Run after 15:31 IST, once the market session has closed.")

stocks = company_equities()
print(f"Company equities (ETFs excluded): {len(stocks)}")
quotes = quote_batches(login(), stocks)
saved = cache_write(stocks, quotes, now.strftime("%Y-%m-%d"))
print(f"Saved {saved} daily highs for {now:%d-%b-%Y}. This cache is ready for the next trading day.")
