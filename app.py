import streamlit as st
import pandas as pd
import numpy as np
import requests
import plotly.graph_objects as go
from datetime import datetime, timedelta, timezone

st.set_page_config(page_title="CoinDCX Crypto Pattern AI", layout="wide")
st.title("CoinDCX Crypto Pattern AI — Version 1")
st.caption("5-minute Futures chart analysis • pattern research • paper trading only")

# Safety is intentionally enforced in this prototype.
LIVE_TRADING_ENABLED = False
st.error("LIVE ORDERS DISABLED — This app cannot place real CoinDCX orders.")

with st.sidebar:
    st.header("Analysis settings")
    default_pair = st.text_input("CoinDCX futures pair", "B-BTC_USDT",
                                 help="Use the exact futures instrument name, e.g. B-BTC_USDT.")
    lookback_days = st.slider("Historical lookback (days)", 1, 90, 30)
    match_threshold = st.slider("Pattern similarity threshold (%)", 60, 99, 85)
    initial_capital = st.number_input("Paper capital (₹)", 1000, 5000, 3000, step=500)
    risk_pct = st.slider("Paper risk per trade (%)", 0.1, 1.0, 0.5, 0.1)
    st.caption("No API key or secret is required. Market data uses CoinDCX public endpoints.")

st.subheader("1. Load chart data")
tab1, tab2 = st.tabs(["Fetch CoinDCX futures candles", "Upload files"])

def fetch_candles(pair, days):
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    url = "https://public.coindcx.com/market_data/candlesticks"
    params = {"pair": pair, "from": int(start.timestamp()),
              "to": int(end.timestamp()), "resolution": "5", "pcode": "f"}
    r = requests.get(url, params=params, timeout=25)
    r.raise_for_status()
    payload = r.json()
    rows = payload.get("data", payload if isinstance(payload, list) else [])
    if not rows:
        raise ValueError("No candle rows returned. Check the exact futures pair and try again.")
    return pd.DataFrame(rows)

with tab1:
    c1, c2 = st.columns([2,1])
    with c1:
        st.write("Fetch public 5-minute futures candles directly from CoinDCX.")
    with c2:
        if st.button("Fetch candles", type="primary"):
            try:
                raw = fetch_candles(default_pair.strip(), lookback_days)
                st.session_state["market_df"] = raw
                st.session_state["source_name"] = f"CoinDCX: {default_pair}"
                st.success(f"Loaded {len(raw):,} candles.")
            except Exception as e:
                st.error(f"Fetch failed: {e}")

with tab2:
    uploaded_csv = st.file_uploader("Upload OHLCV CSV", type=["csv"])
    uploaded_img = st.file_uploader("Upload chart screenshot", type=["png","jpg","jpeg","webp"])
    if uploaded_csv is not None:
        try:
            st.session_state["market_df"] = pd.read_csv(uploaded_csv)
            st.session_state["source_name"] = uploaded_csv.name
            st.success("CSV loaded. Column mapping will be checked below.")
        except Exception as e:
            st.error(f"Could not read CSV: {e}")
    if uploaded_img is not None:
        st.image(uploaded_img, caption="Uploaded chart screenshot")
        st.info("Screenshot is retained for visual review. Exact candle statistics require OHLCV CSV because pixels do not reliably provide exact prices, timestamps or volume.")

if "market_df" not in st.session_state:
    st.info("Fetch CoinDCX candles or upload a CSV to begin.")
    st.stop()

raw = st.session_state["market_df"].copy()
st.caption(f"Data source: {st.session_state.get('source_name','uploaded data')}")

# Normalize common column spellings
raw.columns = [str(c).strip().lower() for c in raw.columns]
aliases = {
    "open": ["open","o"], "high": ["high","h"], "low": ["low","l"],
    "close": ["close","c"], "volume": ["volume","vol","v"],
    "time": ["time","timestamp","date","datetime","t"]
}
rename = {}
for target, opts in aliases.items():
    for col in raw.columns:
        if col in opts:
            rename[col] = target
            break
raw = raw.rename(columns=rename)

required = ["open","high","low","close"]
missing = [x for x in required if x not in raw.columns]
if missing:
    st.error(f"Missing required columns: {', '.join(missing)}. Required: open, high, low, close; time and volume are strongly recommended.")
    st.stop()
if "time" not in raw.columns:
    raw["time"] = np.arange(len(raw))
if "volume" not in raw.columns:
    raw["volume"] = 0.0

for c in ["open","high","low","close","volume"]:
    raw[c] = pd.to_numeric(raw[c], errors="coerce")
raw = raw.dropna(subset=["open","high","low","close"]).copy()
if raw.empty:
    st.error("No valid OHLC rows found.")
    st.stop()

# CoinDCX timestamps are milliseconds; CSV timestamps may be ISO strings.
try:
    numeric_time = pd.to_numeric(raw["time"], errors="coerce")
    if numeric_time.notna().mean() > 0.8:
        unit = "ms" if numeric_time.dropna().median() > 10**11 else "s"
        raw["dt"] = pd.to_datetime(numeric_time, unit=unit, utc=True, errors="coerce")
    else:
        raw["dt"] = pd.to_datetime(raw["time"], utc=True, errors="coerce")
except Exception:
    raw["dt"] = pd.NaT
raw = raw.sort_values("dt" if raw["dt"].notna().any() else "time").reset_index(drop=True)
raw["return_pct"] = raw["close"].pct_change() * 100
raw["range_pct"] = (raw["high"] - raw["low"]) / raw["open"] * 100
raw["body_pct"] = (raw["close"] - raw["open"]) / raw["open"] * 100

st.subheader("2. Market overview")
a,b,c,d = st.columns(4)
a.metric("Candles", f"{len(raw):,}")
b.metric("Latest close", f"{raw.close.iloc[-1]:,.8g}")
c.metric("Last candle change", f"{raw.return_pct.iloc[-1]:+.2f}%" if pd.notna(raw.return_pct.iloc[-1]) else "—")
d.metric("Data span", f"{raw.dt.notna().sum():,} timed rows")

fig = go.Figure(data=[go.Candlestick(x=raw.dt if raw.dt.notna().any() else np.arange(len(raw)),
    open=raw.open, high=raw.high, low=raw.low, close=raw.close, name="5m")])
fig.update_layout(height=430, xaxis_rangeslider_visible=False, margin=dict(l=10,r=10,t=25,b=10))
st.plotly_chart(fig, use_container_width=True)

# Simple swing extraction: local extrema over a 3-candle radius.
radius = 3
highs, lows = raw.high.to_numpy(), raw.low.to_numpy()
swings = []
for i in range(radius, len(raw)-radius):
    if highs[i] == np.max(highs[i-radius:i+radius+1]):
        swings.append((i, "high", highs[i]))
    if lows[i] == np.min(lows[i-radius:i+radius+1]):
        swings.append((i, "low", lows[i]))
swings.sort()

events = []
for j in range(len(swings)-1):
    i1,t1,p1 = swings[j]
    i2,t2,p2 = swings[j+1]
    if t1 == t2:
        continue
    if t1 == "low" and t2 == "high":
        move = (p2/p1-1)*100
        direction = "Pump"
    else:
        move = (p2/p1-1)*100
        direction = "Drop"
    if i2 > i1:
        events.append({"start_idx":i1,"end_idx":i2,"type":direction,
                       "candles":i2-i1,"move_pct":move,
                       "start_time":raw.dt.iloc[i1],"end_time":raw.dt.iloc[i2],
                       "start_price":p1,"end_price":p2})
events_df = pd.DataFrame(events)

st.subheader("3. Repeated hike and fall analysis")
if events_df.empty:
    st.warning("Not enough alternating swing points to calculate hike/fall events.")
else:
    pumps = events_df[events_df.type=="Pump"].copy()
    drops = events_df[events_df.type=="Drop"].copy()
    p1,p2,p3,p4 = st.columns(4)
    p1.metric("Detected pumps", len(pumps))
    p2.metric("Average pump", f"{pumps.move_pct.mean():.2f}%" if len(pumps) else "—")
    p3.metric("Average pump duration", f"{pumps.candles.mean():.1f} candles" if len(pumps) else "—")
    p4.metric("Average drop", f"{drops.move_pct.mean():.2f}%" if len(drops) else "—")
    st.dataframe(events_df.tail(30), use_container_width=True, hide_index=True)

    if len(pumps) and pumps.start_time.notna().any():
        hourly = pumps.dropna(subset=["start_time"]).copy()
        hourly["hour_utc"] = hourly.start_time.dt.hour
        by_hour = hourly.groupby("hour_utc").agg(
            pump_count=("move_pct","size"),
            avg_pump_pct=("move_pct","mean"),
            avg_duration_candles=("candles","mean")).reset_index()
        st.markdown("**Pump timing by UTC hour**")
        st.dataframe(by_hour.sort_values("pump_count",ascending=False), use_container_width=True, hide_index=True)

# Similarity of recent 12-candle return shape against historical windows.
st.subheader("4. Historical pattern matching")
window = 12
threshold = match_threshold / 100
returns = raw.close.pct_change().fillna(0).to_numpy()
matches = []
if len(raw) >= window*2:
    recent = returns[-window:]
    def norm(x):
        sd = np.std(x)
        return (x-np.mean(x))/(sd if sd > 1e-12 else 1.0)
    target = norm(recent)
    for end in range(window, len(returns)-window):
        candidate = returns[end-window:end]
        corr = np.corrcoef(target, norm(candidate))[0,1]
        if np.isfinite(corr) and corr >= threshold:
            future_end = min(end+window, len(raw)-1)
            future_change = (raw.close.iloc[future_end]/raw.close.iloc[end]-1)*100
            matches.append({"match_end_idx":end,"similarity_pct":corr*100,
                            "subsequent_change_pct":future_change,
                            "future_candles_observed":future_end-end,
                            "match_time":raw.dt.iloc[end]})
matches_df = pd.DataFrame(matches)
if matches_df.empty:
    st.info("No historical windows met the selected similarity threshold. Try lowering it or uploading more history.")
else:
    st.metric("Historical matches found", len(matches_df))
    st.metric("Average subsequent move", f"{matches_df.subsequent_change_pct.mean():+.2f}%")
    st.dataframe(matches_df.tail(20), use_container_width=True, hide_index=True)

st.subheader("5. Strategy assessment")
# Conservative illustrative rule: only flag momentum/reversal conditions, never promise prediction.
last = raw.iloc[-1]
recent_change = (raw.close.iloc[-1]/raw.close.iloc[-4]-1)*100 if len(raw)>=4 else 0
last3 = raw.tail(3)
green = int((last3.close > last3.open).sum())
red = int((last3.close < last3.open).sum())
signal = "NO TRADE"
reason = "Insufficient confirmation or mixed recent candles."
if len(raw)>=20:
    if recent_change > 1.0 and green >= 2 and last.close > raw.close.tail(20).mean():
        signal = "LONG WATCH"
        reason = "Recent positive momentum and price above the 20-candle average; wait for a defined entry and stop."
    elif recent_change < -1.0 and red >= 2 and last.close < raw.close.tail(20).mean():
        signal = "SHORT WATCH"
        reason = "Recent negative momentum and price below the 20-candle average; wait for a defined entry and stop."
st.write(f"**Current assessment: {signal}**")
st.write(reason)
st.caption("This is a simple research heuristic, not a validated predictive model. Historical similarity is not a probability of profit.")

# Paper trade book
st.subheader("6. Paper trading simulator")
if "paper_trades" not in st.session_state:
    st.session_state["paper_trades"] = []
with st.form("paper_trade_form"):
    col1,col2,col3,col4 = st.columns(4)
    side = col1.selectbox("Side", ["Long","Short"])
    entry = col2.number_input("Entry price", min_value=0.00000001, value=float(last.close), format="%.8f")
    stop = col3.number_input("Stop price", min_value=0.00000001, value=float(last.close*0.99), format="%.8f")
    target = col4.number_input("Target price", min_value=0.00000001, value=float(last.close*1.02), format="%.8f")
    submitted = st.form_submit_button("Add simulated trade")
if submitted:
    valid = (side=="Long" and stop < entry < target) or (side=="Short" and target < entry < stop)
    if not valid:
        st.error("Check levels: Long requires stop < entry < target; Short requires target < entry < stop.")
    else:
        risk_cash = initial_capital * risk_pct / 100
        stop_distance_pct = abs(entry-stop)/entry
        notional = risk_cash / stop_distance_pct if stop_distance_pct else 0
        st.session_state["paper_trades"].append({
            "time_utc":datetime.now(timezone.utc).isoformat(),
            "pair":default_pair,"side":side,"entry":entry,"stop":stop,"target":target,
            "notional_inr_est":notional,"risk_inr":risk_cash,"status":"OPEN"})
        st.success("Simulated trade added. No exchange order was sent.")
trades = pd.DataFrame(st.session_state["paper_trades"])
if trades.empty:
    st.info("No simulated trades yet.")
else:
    st.dataframe(trades, use_container_width=True, hide_index=True)
    st.download_button("Download paper trade log", trades.to_csv(index=False), "paper_trades.csv", "text/csv")
    if st.button("Clear paper trade log"):
        st.session_state["paper_trades"] = []
        st.rerun()

st.subheader("7. Data quality and limitations")
st.markdown("""
- Candle timestamps are displayed in UTC; convert to India time (IST) when comparing local trading hours.
- Screenshot analysis is visual only. Upload OHLCV CSV for exact candle counts, prices and percentages.
- The swing detector uses a three-candle local-extrema window and is descriptive, not a guaranteed reversal detector.
- Pattern similarity uses normalized recent returns. It does not establish causation or a reliable win probability.
- Paper trade sizing is an estimate and does not yet include actual CoinDCX fees, funding, slippage, leverage or liquidation mechanics.
- Live order code is intentionally absent. Do not paste API keys or secrets into this prototype.
""")
st.caption("Prototype v1 • CoinDCX public market data • Paper trading only")
