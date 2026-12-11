"""Third paper book: the 200-day trend rule.

Hold only while the daily close is above the 200-day simple moving average, exit on the first close
below it, and pick from a fixed shortlist by 6-month total return, top 3, one third of equity each.
Stocks and crypto. Orders queue at a close and fill at the next run's close, one session later, the
same lag the other two books use. The 200-day average doubles as the position's stop level.
"""
import datetime
import data, ledger

UNIVERSE=["AAPL","MSFT","NVDA","AMZN","GOOGL","META","JPM","XOM","JNJ","WMT","BTC-USD","ETH-USD"]
SLOTS=3
SMA_N=200
LOOKBACK_DAYS=182

def sma(closes,n=SMA_N):
    if len(closes)<n: return None
    return sum(closes[-n:])/n

def ret6m(bars):
    if len(bars)<60: return None
    target=datetime.date.fromisoformat(bars[-1]["d"])-datetime.timedelta(days=LOOKBACK_DAYS)
    base=None
    for b in bars:
        if datetime.date.fromisoformat(b["d"])>=target: base=b; break
    if not base: return None
    return bars[-1]["c"]/base["c"]-1

def metrics(px):
    out={}
    for sym,bars in px.items():
        closes=[b["c"] for b in bars]
        s=sma(closes); r=ret6m(bars)
        if s is None or r is None: continue
        out[sym]=dict(close=closes[-1],sma=s,ret6=r,above=closes[-1]>s,date=bars[-1]["d"])
    return out

def step(s,px,today):
    """Fill the previous run's queued orders at today's close, then queue this run's signals."""
    notes=[]
    for o in list(s.get("pending",[])):
        bars=px.get(o["sym"])
        if not bars: continue
        last=bars[-1]["c"]
        if o["side"]=="BUY":
            if ledger.buy(s,o["sym"],last,o["dollars"],today,o["reason"],o["stop_pct"]):
                notes.append(dict(kind="BUY",sym=o["sym"],px=last,why=o["reason"]))
        else:
            pl=ledger.sell(s,o["sym"],last,today,o["reason"])
            if pl is not None:
                notes.append(dict(kind="SELL",sym=o["sym"],px=last,pl=pl,why=o["reason"]))
    s["pending"]=[]

    m=metrics(px)
    if not m: return notes

    for sym in list(s["positions"]):
        q=m.get(sym)
        if not q or q["above"]: continue
        s["pending"].append(dict(side="SELL",sym=sym,reason=(
            f"Trend exit: close {q['close']:,.2f} is below the 200-day average {q['sma']:,.2f} "
            f"({(q['close']/q['sma']-1)*100:+.1f}%).")))

    leaving={o["sym"] for o in s["pending"] if o["side"]=="SELL"}
    held={p for p in s["positions"] if p not in leaving}
    slots=SLOTS-len(held)
    ranked=sorted([k for k,v in m.items() if v["above"]],key=lambda k:-m[k]["ret6"])
    eq=ledger.equity(s,{k:v["close"] for k,v in m.items()})
    size=eq/SLOTS
    for sym in ranked[:SLOTS]:
        if slots<=0: break
        if sym in held: continue
        q=m[sym]
        stop_pct=max(0.01,1-q["sma"]/q["close"])
        s["pending"].append(dict(side="BUY",sym=sym,dollars=size,stop_pct=stop_pct,reason=(
            f"Trend entry: close {q['close']:,.2f} is above the 200-day average {q['sma']:,.2f}, and its "
            f"6-month return {q['ret6']*100:+.1f}% ranks in the top {SLOTS} of the shortlist. "
            f"Exit trigger: the first close below {q['sma']:,.2f}.")))
        held.add(sym); slots-=1
    return notes

if __name__=="__main__":
    import json, os
    px=data.fetch_all(UNIVERSE,rng="2y")
    today=px["SPY"][-1]["d"] if "SPY" in px else max(b[-1]["d"] for b in px.values())
    s=ledger.load()
    if s.get("last_run")!=today:
        notes=step(s,px,today)
        ledger.mark(s,today,{k:v[-1]["c"] for k,v in px.items()},px.get("SPY",list(px.values())[0])[-1]["c"])
        s["last_run"]=today; ledger.save(s)
    print(json.dumps(dict(today=today,summary=ledger.summary(s),pending=s["pending"],
                          positions={k:round(v["entry"],2) for k,v in s["positions"].items()}),indent=1,default=str))
