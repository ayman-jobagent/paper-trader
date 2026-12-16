"""Intraday paper book v1 (rules only, long only, flat every close). Paper money, no broker.
Data: Yahoo 5-minute bars (free, delayed, indicative only). Safe to run late or twice: every run replays
all complete 5-minute bars after state_intraday.json["last_bar"] in order, so a skipped cron run is caught up.

Strategy: opening-range breakout (ORB).
 - Opening range (OR) = first 30 min (09:30-10:00 ET). No trades inside it.
 - Entry signal at the close of a bar from 10:00 to 15:25 ET, filled at the NEXT bar's open plus slippage:
     close > OR high, close within 1.2% of OR high (no chasing), close > day VWAP, bar volume >= 1.5x the
     day's average bar volume so far, OR range between 0.3% and 2.5% of price, SPY above its own VWAP.
 - Stop = OR low (skipped if that is more than 1.5% below the fill). Target = 2R. Stop is checked before target
   inside a bar (conservative). Everything is closed at the 15:50 ET bar open.
 - Risk 0.5% of equity per trade, notional capped at 20% of equity, max 5 open, max 8 entries a day, one entry per
   symbol a day, no new entries after the day is down 1.5%.
 - Slippage 0.1% on every fill, same as the swing book."""
import os, sys, json, time, html, datetime as dt, urllib.request, urllib.parse
from zoneinfo import ZoneInfo
import data
NY=ZoneInfo("America/New_York")
ENTRY_RULE=None   # test hook: backtests swap in a random rule to measure the edge
FILE=os.environ.get("INTRADAY_FILE","state_intraday.json")
DRY=bool(os.environ.get("DRYRUN"))
START=100000.0; SLIP=0.001; RISK_PCT=0.005; MAX_NOTIONAL=0.20; MAX_OPEN=5; MAX_ENTRIES=8
STOP_SLIP=0.0025   # a triggered stop is a market order, so it fills worse than the trigger
COMM_MIN=1.0; COMM_SHARE=0.005; SEC_FEE=0.0000278; TAF=0.000166; TAF_MAX=7.27   # same cost model as the swing books
DAY_LOSS_HALT=0.015; OR_END=(10,0); LAST_ENTRY=(15,25); FLAT=(15,50); MAX_STOP_PCT=0.015; TARGET_R=2.0
UNIVERSE=data.FALLBACK[:90]
E=html.escape

def load():
    if os.path.exists(FILE): return json.load(open(FILE))
    return dict(cash=START,positions={},trades=[],equity=[],bench=[],start_date=None,last_run=None,pending=[],
                last_bar=0,day=None,day_start_eq=START,entries_today=0,traded_today=[],halted=False,label="delayed free data")
def save(s):
    if not DRY: json.dump(s,open(FILE,"w"),indent=1)

def fees(shares,proceeds,is_sell):
    c=max(COMM_MIN,shares*COMM_SHARE)
    if is_sell: c+=proceeds*SEC_FEE+min(TAF_MAX,shares*TAF)
    return round(c,2)

def bars5(sym):
    raw=data._get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=5d&interval=5m")
    if not raw: return None
    try:
        r=json.loads(raw)["chart"]["result"][0]; q=r["indicators"]["quote"][0]; out=[]
        for i,t in enumerate(r["timestamp"]):
            if None in (q["open"][i],q["high"][i],q["low"][i],q["close"][i]): continue
            out.append(dict(ts=t,o=q["open"][i],h=q["high"][i],l=q["low"][i],c=q["close"][i],v=q["volume"][i] or 0))
        return out
    except Exception: return None

def half_day(day):
    """US equity half days (close 13:00 ET): day after Thanksgiving, Dec 24 (weekday), Jul 3 (weekday)."""
    d=dt.date.fromisoformat(day)
    if d.month==11 and d.weekday()==4 and 23<=d.day<=29: return True
    if d.month==12 and d.day==24 and d.weekday()<5: return True
    if d.month==7 and d.day==3 and d.weekday()<5: return True
    return False
def sess(day):
    """(last entry bar start, flat bar start, final bar start) in ET"""
    return ((12,25),(12,50),(12,55)) if half_day(day) else (LAST_ENTRY,FLAT,(15,55))
def hm(ts): d=dt.datetime.fromtimestamp(ts,NY); return (d.hour,d.minute)
def dkey(ts): return dt.datetime.fromtimestamp(ts,NY).strftime("%Y-%m-%d")

def fetch(now_ts):
    import concurrent.futures as cf
    syms=["SPY"]+UNIVERSE; out={}
    with cf.ThreadPoolExecutor(8) as ex:
        for s,b in zip(syms,ex.map(bars5,syms)):
            if b: out[s]=[x for x in b if x["ts"]+300+180<=now_ts]      # complete bars only, plus 3 min for Yahoo to finalise the bar
    return out

def equity(s,last):
    return s["cash"]+sum(p["shares"]*last.get(sym,p["entry"]) for sym,p in s["positions"].items())

def fill_buy(s,sym,bar,sig,day,notes):
    px=bar["o"]*(1+SLIP); stop=sig["stop"]; risk=px-stop
    if risk<=0 or risk/px>MAX_STOP_PCT: return False
    eq=equity(s,{})
    sh=int(min(eq*RISK_PCT/risk, eq*MAX_NOTIONAL/px, s["cash"]/px))
    if sh<1 or len(s["positions"])>=MAX_OPEN: return False
    cost=sh*px+fees(sh,0,False)
    if cost>s["cash"]: return False
    s["cash"]-=cost
    p=dict(shares=sh,entry=px,entry_date=day,entry_ts=bar["ts"],stop=stop,target=px+TARGET_R*risk,high=px,reason=sig["reason"],cost=cost)
    s["positions"][sym]=p
    s["trades"].append(dict(date=day,time=dt.datetime.fromtimestamp(bar["ts"],NY).strftime("%H:%M"),side="BUY",sym=sym,shares=sh,price=round(px,2),fee=round(cost-sh*px,2),reason=sig["reason"]))
    notes.append(dict(kind="BUY",sym=sym,px=px,shares=sh,stop=stop,target=p["target"],why=sig["reason"]))
    return True

def fill_sell(s,sym,price,bar,day,why,notes):
    p=s["positions"].pop(sym); px=price*(1-SLIP); pr=p["shares"]*px; fee=fees(p["shares"],pr,True); s["cash"]+=pr-fee; pl=pr-fee-p.get("cost",p["shares"]*p["entry"])
    s["trades"].append(dict(date=day,time=dt.datetime.fromtimestamp(bar["ts"],NY).strftime("%H:%M"),side="SELL",sym=sym,shares=p["shares"],price=round(px,2),fee=fee,reason=why,pl=round(pl,2),pl_pct=round(px/p["entry"]-1,4)))
    notes.append(dict(kind="SELL",sym=sym,px=px,pl=pl,why=why,pct=px/p["entry"]-1))

def mark(s,day,last,spy_d):
    eq=equity(s,last); c=spy_d[-1]["c"]
    if s["start_date"] is None: s["start_date"]=day; s["bench0"]=spy_d[0]["o"]
    for k,v in (("equity",dict(d=day,eq=round(eq,2))),("bench",dict(d=day,c=round(c,2)))):
        if s[k] and s[k][-1]["d"]==day: s[k][-1]=v
        else: s[k].append(v)
    return eq

def tg(text):
    tok=os.environ.get("TELEGRAM_TOKEN"); cid=os.environ.get("TELEGRAM_CHAT_ID")
    if DRY or not tok or not cid: print(text); return
    urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage",
        data=urllib.parse.urlencode(dict(chat_id=cid,text=text[:3900],parse_mode="HTML",disable_web_page_preview="true")).encode()),timeout=30).read()

def money(x): return f"${x:,.2f}"
def event_block(n):
    sym=E(n["sym"])
    if n["kind"]=="BUY":
        return "\n".join([f"<b>{sym}</b>  bought (intraday)",f"Price: {money(n['px'])}",f"Shares: {n['shares']}",
            f"Stop: {money(n['stop'])}",f"Target: {money(n['target'])}",f"Why: {E(n['why'])}"])
    return "\n".join([f"<b>{sym}</b>  closed (intraday)",f"Price: {money(n['px'])}",f"P/L: {'+' if n['pl']>=0 else '-'}${abs(n['pl']):,.0f} ({n['pct']*100:+.2f}%)",f"Reason: {E(n['why'])}"])

def main():
    s=load(); now=int(time.time())
    px=fetch(now)
    if "SPY" not in px or not px["SPY"]: print("no SPY 5m data, abort"); return
    days=sorted({dkey(b["ts"]) for b in px["SPY"]})
    if not s["last_bar"] and not os.environ.get("REPLAY"): days=[d for d in days if d==dt.datetime.now(NY).strftime("%Y-%m-%d")]    # fresh book: start with today, never replay history live
    if not days: print('no bars for today yet (market closed or before the open)'); return
    notes=[]; closed_days=[]
    def done(day,last,spy_d):
        eq=mark(s,day,last,spy_d); closed_days.append((day,eq))
    for day in days:
        if s["last_bar"] and day<dkey(s["last_bar"]): continue
        process_day(s,day,px,notes,done)
    if s["day"]:
        spyd=[b for b in px["SPY"] if dkey(b["ts"])==s["day"]]
        if spyd: mark(s,s["day"],{k:[b for b in v if dkey(b["ts"])==s["day"]][-1]["c"] for k,v in px.items() if [b for b in v if dkey(b["ts"])==s["day"]]},spyd)
    s["last_run"]=dt.datetime.now(dt.timezone.utc).isoformat()[:16]
    save(s)
    L=[]
    if notes:
        head=f"<b>Intraday paper book</b> (delayed free data, indicative)"
        tg("\n\n".join([head]+[event_block(n) for n in notes]))
    for day,eq in closed_days:
        day_trades=[t for t in s["trades"] if t["date"]==day and t["side"]=="SELL"]
        pl=sum(t["pl"] for t in day_trades); wins=sum(t["pl"]>0 for t in day_trades)
        tg("\n\n".join([f"<b>Intraday close, {E(day)}</b>",f"Equity: <b>${eq:,.0f}</b> ({(eq/START-1)*100:+.2f}% since start)\nDay P/L: {'+' if pl>=0 else '-'}${abs(pl):,.0f}\nTrades closed: {len(day_trades)} ({wins} wins)",
            '<a href="https://ayman-jobagent.github.io/paper-trader/">Full journal</a>']))
    if DRY:
        for t in s["trades"]: print(t["date"],t.get("time",""),t["side"],t["sym"],t["shares"],t["price"],t.get("pl",""),t["reason"][:60])
        print("equity",[e for e in s["equity"]],"cash",round(s["cash"],2))
    print("notes",len(notes),"last_bar",s["last_bar"],"positions",list(s["positions"]))

def process_day(s,day,px,notes,done):
    """Replays the whole day's bars for running stats (VWAP, opening range) but only acts on bars after last_bar."""
    skip_until=s["last_bar"] if s["day"]==day else 0
    if s["day"]!=day:
        s.update(day=day,day_start_eq=equity(s,{}),entries_today=0,traded_today=[],halted=False,pending=[])
    LASTE,FLATT,FINAL=sess(day)
    act={b["ts"] for b in px["SPY"] if dkey(b["ts"])==day and b["ts"]>skip_until}
    if not act: return
    spy_d=[b for b in px["SPY"] if dkey(b["ts"])==day]
    byday={sym:{b["ts"]:b for b in bs if dkey(b["ts"])==day} for sym,bs in px.items()}
    cum={sym:dict(pv=0.0,v=0.0,n=0,orh=None,orl=None) for sym in px}
    last={}
    for sb in spy_d:
        t=sb["ts"]; h=hm(t); live=t in act
        if live:
            for o in list(s["pending"]):
                b=byday.get(o["sym"],{}).get(t)
                if b and h<FLATT:
                    if not fill_buy(s,o["sym"],b,o,day,notes): s["entries_today"]=max(0,s["entries_today"]-1)
            s["pending"]=[]
            for sym in list(s["positions"]):
                b=byday.get(sym,{}).get(t)
                if not b: continue
                p=s["positions"][sym]
                if h>=FLATT: fill_sell(s,sym,b["o"],b,day,"Flat before the close (no overnight risk in this book)",notes); continue
                if b["l"]<=p["stop"]: fill_sell(s,sym,max(b["l"],min(b["o"],p["stop"])*(1-STOP_SLIP)),b,day,f"Stopped out at the opening-range low ({p['stop']:.2f})",notes)
                elif b["h"]>=p["target"]: fill_sell(s,sym,max(b["o"],p["target"]),b,day,f"Hit the 2R target ({p['target']:.2f})",notes)
        for sym in px:
            b=byday[sym].get(t)
            if not b: continue
            c=cum[sym]; tp=(b["h"]+b["l"]+b["c"])/3; c["pv"]+=tp*b["v"]; c["v"]+=b["v"]; c["n"]+=1; last[sym]=b["c"]
            if h<OR_END: c["orh"]=max(c["orh"] or 0,b["h"]); c["orl"]=min(c["orl"] or 1e12,b["l"])
        if not live: continue
        eq=equity(s,last)
        if eq<=s["day_start_eq"]*(1-DAY_LOSS_HALT): s["halted"]=True
        if OR_END<=h<=LASTE and not s["halted"] and s["entries_today"]<MAX_ENTRIES:
            sp=cum["SPY"]
            if sp["v"]>0 and sb["c"]>sp["pv"]/sp["v"]:
                cands=[]
                for sym in UNIVERSE:
                    b=byday.get(sym,{}).get(t); c=cum.get(sym)
                    if not b or not c or c["orh"] is None or c["v"]<=0: continue
                    if sym in s["positions"] or sym in s["traded_today"]: continue
                    orh,orl=c["orh"],c["orl"]; rng=(orh-orl)/b["c"]; vwap=c["pv"]/c["v"]; avgv=c["v"]/c["n"]; vr=b["v"]/avgv if avgv else 0
                    ok=(ENTRY_RULE(b,orh,orl,vr,vwap,rng) if ENTRY_RULE else (b["c"]>orh and b["c"]<=orh*1.012 and b["c"]>vwap and vr>=1.5 and 0.003<=rng<=0.025))
                    if ok:
                        why=(f"Opening-range breakout: close {b['c']:.2f} above the 30-minute high {orh:.2f}, above VWAP {vwap:.2f}, "
                             f"volume {vr:.1f}x the day's average, SPY above its VWAP. Stop at the range low {orl:.2f}, target 2R, flat by 15:50 ET")
                        cands.append((vr,dict(sym=sym,stop=orl,reason=why)))
                cands.sort(key=lambda x:-x[0])
                for vr,sig in cands:
                    if s["entries_today"]>=MAX_ENTRIES or len(s["positions"])+len(s["pending"])>=MAX_OPEN: break
                    s["pending"].append(sig); s["traded_today"].append(sig["sym"]); s["entries_today"]+=1
        s["last_bar"]=t
        if h>=FINAL and s.get("closed")!=day:
            # safety net: anything still open (missing flat bar) is closed at its last price
            for sym in list(s["positions"]):
                lb=[b for b in px[sym] if dkey(b["ts"])==day]
                if lb: fill_sell(s,sym,lb[-1]["c"],lb[-1],day,"Flat at the last bar of the session (safety net)",notes)
            s["closed"]=day; done(day,last,spy_d)

if __name__=="__main__": main()
