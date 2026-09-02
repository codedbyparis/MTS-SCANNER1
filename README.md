📈 MTS Scanner — NSE Intraday Stock Scanner

An automated Python-based stock scanner for identifying NSE stocks that match the MTS (Market Trading Strategy) setup using market data from the Angel One SmartAPI.

🚀 Features
📊 Scans NSE stocks
⚡ Uses Angel One SmartAPI for market data
🔍 Identifies stocks matching the MTS strategy
📈 Uses the previous trading day's high
🕘 Analyzes the opening 5-minute candles
💾 Uses a daily-high cache to reduce API requests
🚫 Separates company equities from ETFs
📦 Supports batch processing for large stock lists
📌 MTS Strategy

The scanner uses the opening candles of the trading session:

9:15–9:20 AM → First 5-minute candle
9:20–9:25 AM → Second 5-minute candle

The setup checks conditions including:

9:15 AM Open < Previous Day High
9:15 AM Close > Previous Day High
9:20–9:25 AM Close > 9:15 AM Open

The scanner can be started after the second candle has completed.

🕘 Recommended Scan Time
09:15 – 09:20  → First candle
09:20 – 09:25  → Second candle
09:25          → Required candles completed
09:26          → Start scanner
🗂️ Project Structure
MTS-Scanner/
│
├── main.py
├── all_stocks.py
├── all_stocks_common.py
├── cache_builder.py
├── security_id_list.csv
├── config.example.py
├── requirements.txt
└── .gitignore
⚙️ Installation
1. Clone the repository
git clone YOUR_REPOSITORY_URL
cd MTS-Scanner
2. Create a virtual environment
python -m venv venv
3. Activate the environment

Windows:

venv\Scripts\activate
4. Install dependencies
pip install -r requirements.txt
🔐 Configuration

Create your local config.py using config.example.py.

Add your Angel One SmartAPI credentials to config.py.

Never upload config.py or API credentials to GitHub.

Keep sensitive information such as:

API Key
Client ID
Password/PIN
TOTP Secret

private.

▶️ Run the Scanner
python main.py
💾 Daily Cache

The project prepares a daily cache of previous trading-day highs.

The cache-building process is:

NSE Stock List
      ↓
Company Equities
      ↓
Market Data
      ↓
Daily High
      ↓
Cache
      ↓
Next Trading Day

The cache builder is designed to run after the market session so the data is ready for the next trading day.

🛠️ Technologies
Python
Pandas
Angel One SmartAPI
PyOTP
NSE Market Data
REST APIs
⚠️ Disclaimer

This project is created for educational and research purposes only.

The scanner only identifies stocks based on predefined conditions. It does not guarantee profits or trading success.

Always perform your own analysis and understand the risks before making any investment or trading decision.

🔮 Future Improvements
Real-time scanning
Faster API processing
Telegram alerts
Web dashboard
Backtesting
Trade-performance tracking
Automated deployment

👨‍💻 Author
Paris Nayyar

Built as an NSE stock-scanning and algorithmic trading research project.