# CoinDCX Crypto Pattern AI — v1

## Included
- CoinDCX public 5-minute futures candle fetcher
- OHLCV CSV upload
- Chart screenshot upload for visual reference
- Candle chart and price-change calculations
- Basic swing-based pump/drop detection
- UTC-hour pump summary
- Historical 12-candle return-shape similarity search
- Conservative LONG WATCH / SHORT WATCH / NO TRADE assessment
- Local session paper-trade log and CSV export

## Run locally
1. Install Python 3.10+.
2. Open a terminal in this folder.
3. Run:
   ```bash
   pip install -r requirements.txt
   streamlit run app.py
   ```
4. Open the local URL Streamlit prints.

## CoinDCX public data
The app requests public futures candlesticks from:
`https://public.coindcx.com/market_data/candlesticks`
with `resolution=5` and `pcode=f`.

Use the exact instrument pair format from CoinDCX, for example `B-BTC_USDT`.
CoinDCX API docs: https://docs.coindcx.com/

## CSV format
Required columns: `open, high, low, close`
Recommended columns: `time, volume`

`time` can be ISO datetime or Unix seconds/milliseconds. Common aliases such as `o,h,l,c,v,t` are accepted.

## Safety
- Live trading is not implemented and cannot be enabled in this build.
- Do not enter API keys, secrets, passwords or recovery codes.
- Paper trade sizing is an approximation; fees, funding, slippage, leverage and liquidation are not modelled.
- Similarity matches are historical analogues, not guaranteed forecasts.
- The app does not validate strategy profitability. Backtest and paper trade on out-of-sample data before considering any real execution system.
