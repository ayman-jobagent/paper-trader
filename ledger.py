"""Virtual portfolio. Pure bookkeeping: no network, no strategy. State lives in state.json."""
import json, os
START_CASH=100000.0; SLIPPAGE=0.001   # 0.1% worse than the open on every fill
STOP_SLIP=0.0025   # a triggered stop is a market order, so it fills worse than the trigger
COMM_MIN=1.0; COMM_SHARE=0.005   # $1 minimum, half a cent a share
SEC_FEE=0.0000278; TAF=0.000166; TAF_MAX=7.27   # US regulatory fees, sells only
FILE="state.json"

def load():
    if os.path.exists(FILE): return json.load(open(FILE))
    return dict(cash=START_CASH,positions={},trades=[],equity=[],bench=[],start_date=None,last_run=None,pending=[])

def save(s): json.dump(s,open(FILE,"w"),indent=1)

def fees(shares,proceeds,is_sell):
    c=max(COMM_MIN,shares*COMM_SHARE)
    if is_sell: c+=proceeds*SEC_FEE+min(TAF_MAX,shares*TAF)
    return round(c,2)

def stop_fill(bar,stop):
    """A triggered stop is a market order: the worse of the stop and the open, plus a penalty, never below the bar low."""
    return max(bar["l"],min(bar["o"],stop)*(1-STOP_SLIP))

def buy(s,sym,price,dollars,date,reason,stop_pct):
    px=price*(1+SLIPPAGE); sh=int(dollars//px)
    if sh<1: return False
    cost=sh*px+fees(sh,0,False)
    if cost>s["cash"]: return False
    s["cash"]-=cost
    s["positions"][sym]=dict(shares=sh,entry=px,entry_date=date,stop=px*(1-stop_pct),high=px,reason=reason,cost=cost)
    s["trades"].append(dict(date=date,side="BUY",sym=sym,shares=sh,price=round(px,2),fee=round(cost-sh*px,2),reason=reason))
    return True

def sell(s,sym,price,date,reason):
    p=s["positions"].pop(sym,None)
    if not p: return None
    px=price*(1-SLIPPAGE); proceeds=p["shares"]*px; fee=fees(p["shares"],proceeds,True); s["cash"]+=proceeds-fee
    pl=proceeds-fee-p.get("cost",p["shares"]*p["entry"])
    s["trades"].append(dict(date=date,side="SELL",sym=sym,shares=p["shares"],price=round(px,2),fee=fee,reason=reason,pl=round(pl,2),pl_pct=round(px/p["entry"]-1,4)))
    return pl

def equity(s,last):
    return s["cash"]+sum(p["shares"]*last.get(sym,p["entry"]) for sym,p in s["positions"].items())

def mark(s,date,last,bench_close):
    eq=equity(s,last)
    if s["start_date"] is None: s["start_date"]=date; s["bench0"]=bench_close
    s["equity"].append(dict(d=date,eq=round(eq,2)))
    s["bench"].append(dict(d=date,c=round(bench_close,2)))
    s["equity"]=s["equity"][-800:]; s["bench"]=s["bench"][-800:]
    return eq

def summary(s):
    if not s["equity"]: return "no data yet"
    eq=s["equity"][-1]["eq"]; ret=eq/START_CASH-1
    b=s["bench"][-1]["c"]/s.get("bench0",s["bench"][0]["c"])-1
    sells=[t for t in s["trades"] if t["side"]=="SELL"]; wins=[t for t in sells if t["pl"]>0]
    peak=max(e["eq"] for e in s["equity"]); dd=min(e["eq"]/max(x["eq"] for x in s["equity"][:i+1])-1 for i,e in enumerate(s["equity"]))
    return dict(equity=eq,ret=ret,spy=b,alpha=ret-b,closed=len(sells),win_rate=(len(wins)/len(sells) if sells else None),max_dd=dd,open=len(s["positions"]))
