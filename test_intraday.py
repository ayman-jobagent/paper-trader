"""Synthetic-data checks for intraday.py. Run: python test_intraday.py"""
import datetime as dt, intraday as I
NY=I.NY
def ts(day,h,m): return int(dt.datetime.fromisoformat(f"{day}T{h:02d}:{m:02d}:00").replace(tzinfo=NY).timestamp())
def mk(day,fn,start=(9,30),end=(15,55)):
    out=[]; t=dt.datetime.fromisoformat(f"{day}T{start[0]:02d}:{start[1]:02d}:00")
    while (t.hour,t.minute)<=end:
        o,h,l,c,v=fn(t.hour,t.minute); out.append(dict(ts=int(t.replace(tzinfo=NY).timestamp()),o=o,h=h,l=l,c=c,v=v)); t+=dt.timedelta(minutes=5)
    return out
def run(px,day):
    s=I.load.__wrapped__() if hasattr(I.load,"__wrapped__") else dict(cash=I.START,positions={},trades=[],equity=[],bench=[],start_date=None,last_run=None,pending=[],last_bar=0,day=None,day_start_eq=I.START,entries_today=0,traded_today=[],halted=False)
    notes=[]; closed=[]
    I.process_day(s,day,px,notes,lambda d,l,sp:closed.append(d)); return s,notes,closed
D="2026-12-02"
def spy_up(h,m): k=(h-9)*60+m-570; p=700+k*0.01; return (p,p+0.05,p-0.05,p+0.01,1e6)
def stock(h,m,breakout=(10,10),gap=False):
    k=(h-9)*60+m-570
    if (h,m)<(10,0): base=100+0.1*((k//5)%3); return (base,base+0.2,base-0.2,base,1e5)    # OR: high 100.4 low ~99.8 -> range 0.6%
    if (h,m)<breakout: return (100.1,100.3,99.95,100.1,1e5)
    if (h,m)==breakout: return (100.2,100.9,100.2,100.8,4e5)                                 # close 100.8 > OR high 100.4, vol 4x
    return (100.8,100.9,100.7,100.8,1e5)
fails=0
def check(name,cond,info=""):
    global fails
    print(("PASS " if cond else "FAIL ")+name,info); fails+= (not cond)
# 1 breakout -> entry at NEXT bar open, not signal bar
px={"SPY":mk(D,spy_up),"AAA":mk(D,stock)}
I.UNIVERSE=["AAA"]
s,n,c=run(px,D)
buys=[t for t in s["trades"] if t["side"]=="BUY"]
check("one entry",len(buys)==1,buys[:1])
check("entry time is the bar AFTER the signal bar (10:15)",buys and buys[0]["time"]=="10:15",buys[0]["time"] if buys else "")
check("entry price = next open*(1+slip)",buys and abs(buys[0]["price"]-round(100.8*1.001,2))<0.02,buys[0]["price"] if buys else "")
sells=[t for t in s["trades"] if t["side"]=="SELL"]
check("flat at 15:50",sells and sells[-1]["time"]=="15:50" and not s["positions"],sells[-1] if sells else "")
check("day closed once",c==[D],c)
# 2 no lookahead: a breakout whose close happens only inside the OR bar does nothing
def early(h,m):
    r=stock(h,m,breakout=(9,45)); return r
s,n,c=run({"SPY":mk(D,spy_up),"AAA":mk(D,early)},D)
check("no trades inside the opening range",not [t for t in s["trades"] if t["time"]<"10:05"],s["trades"][:1])
# 3 stop hit
def stopper(h,m):
    r=stock(h,m)
    if (h,m)==(11,0): return (100.8,100.8,99.0,99.2,1e5)
    if (h,m)>(11,0): return (99.2,99.3,99.1,99.2,1e5)
    return r
s,n,c=run({"SPY":mk(D,spy_up),"AAA":mk(D,stopper)},D)
sl=[t for t in s["trades"] if t["side"]=="SELL"]
b=[t for t in s["trades"] if t["side"]=="BUY"]
check("stop fills at stop (OR low) less slippage, loss",sl and "Stopped" in sl[0]["reason"] and sl[0]["pl"]<0,sl[0] if sl else "")
check("loss within the 0.5% risk budget (notional cap can make it smaller)",sl and -520<sl[0]["pl"]<0,sl[0]["pl"] if sl else "")
# 4 gap down through the stop fills at the (worse) open
def gapdown(h,m):
    if (h,m)==(11,0): return (98.0,98.2,97.5,98.0,1e5)
    if (h,m)>(11,0): return (98.0,98.1,97.9,98.0,1e5)
    return stock(h,m)
s,n,c=run({"SPY":mk(D,spy_up),"AAA":mk(D,gapdown)},D)
sl=[t for t in s["trades"] if t["side"]=="SELL"]
check("gap below stop fills at the open, not the stop",sl and sl[0]["price"]<=98.0,sl[0]["price"] if sl else "")
# 5 target
def tgt(h,m):
    if (h,m)==(11,0): return (100.8,103.6,100.8,103.4,1e5)
    if (h,m)>(11,0): return (103.4,103.5,103.3,103.4,1e5)
    return stock(h,m)
s,n,c=run({"SPY":mk(D,spy_up),"AAA":mk(D,tgt)},D)
sl=[t for t in s["trades"] if t["side"]=="SELL"]
check("2R target hit",sl and "target" in sl[0]["reason"] and sl[0]["pl"]>0,sl[0] if sl else "")
# 6 SPY below VWAP blocks entries
def spy_dn(h,m): k=(h-9)*60+m-570; p=700-k*0.05; return (p,p+0.05,p-0.05,p-0.01,1e6)
s,n,c=run({"SPY":mk(D,spy_dn),"AAA":mk(D,stock)},D)
check("SPY filter blocks entries",not s["trades"])
# 7 half day (Fri after Thanksgiving 2026-11-27): flat at 12:50, closes at 12:55
H="2026-11-27"
check("half-day detected",I.half_day(H) and not I.half_day("2026-11-26") and I.half_day("2026-12-24") and not I.half_day("2026-12-25"))
s,n,c=run({"SPY":mk(H,spy_up,end=(12,55)),"AAA":mk(H,stock,end=(12,55))},H)
sl=[t for t in s["trades"] if t["side"]=="SELL"]
check("half day: flat at 12:50, no overnight, day closed",sl and sl[-1]["time"]=="12:50" and not s["positions"] and c==[H],(sl[-1]["time"] if sl else "",c))
# 8 missing flat bar -> safety net closes
px={"SPY":mk(D,spy_up),"AAA":[b for b in mk(D,stock) if I.hm(b["ts"]) not in ((15,50),(15,55))]}
s,n,c=run(px,D)
check("safety net closes a position whose flat bar is missing",not s["positions"] and c==[D],[t["reason"][:30] for t in s["trades"] if t["side"]=="SELL"])
# 9 idempotent: second run with same data does nothing
s,n,c=run({"SPY":mk(D,spy_up),"AAA":mk(D,stock)},D)
cnt=len(s["trades"]); I.process_day(s,D,{"SPY":mk(D,spy_up),"AAA":mk(D,stock)},[],lambda *a:None)
check("duplicate run adds no trades",len(s["trades"])==cnt,(cnt,len(s["trades"])))
# 10 partial day then resume equals one full pass
full,_,_=run({"SPY":mk(D,spy_up),"AAA":mk(D,stock)},D)
part={"SPY":mk(D,spy_up,end=(11,30)),"AAA":mk(D,stock,end=(11,30))}
s2,_,_=run(part,D); I.process_day(s2,D,{"SPY":mk(D,spy_up),"AAA":mk(D,stock)},[],lambda *a:None)
check("resume after a partial run equals a single pass",[ (t["side"],t["time"],t["price"]) for t in s2["trades"]]==[(t["side"],t["time"],t["price"]) for t in full["trades"]],(len(s2["trades"]),len(full["trades"])))
print("FAILED" if fails else "ALL PASSED",fails)
