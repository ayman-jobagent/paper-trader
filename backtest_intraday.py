"""Backtest intraday.py on ~60 days of Yahoo 5m bars. python backtest_intraday.py"""
import json, random, statistics as st, concurrent.futures as cf, urllib.parse, sys, pickle, os
import intraday as I, data
RNG=os.environ.get("BT_RANGE","60d")
def b5(sym):
    raw=data._get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={RNG}&interval=5m")
    if not raw: return None
    try:
        r=json.loads(raw)["chart"]["result"][0]; q=r["indicators"]["quote"][0]; out=[]
        for i,t in enumerate(r["timestamp"]):
            if None in (q["open"][i],q["high"][i],q["low"][i],q["close"][i]): continue
            out.append(dict(ts=t,o=q["open"][i],h=q["high"][i],l=q["low"][i],c=q["close"][i],v=q["volume"][i] or 0))
        return out
    except Exception: return None
if os.path.exists("/tmp/bt.pkl"): px=pickle.load(open("/tmp/bt.pkl","rb"))
else:
    syms=["SPY"]+I.UNIVERSE; px={}
    with cf.ThreadPoolExecutor(8) as ex:
        for s,b in zip(syms,ex.map(b5,syms)):
            if b: px[s]=b
    pickle.dump(px,open("/tmp/bt.pkl","wb"))
days=sorted({I.dkey(b["ts"]) for b in px["SPY"]})
print("symbols",len(px)-1,"days",len(days),days[0],days[-1])
def run(rule=None):
    I.ENTRY_RULE=rule
    s=dict(cash=I.START,positions={},trades=[],equity=[],bench=[],start_date=None,last_run=None,pending=[],last_bar=0,day=None,day_start_eq=I.START,entries_today=0,traded_today=[],halted=False)
    notes=[]
    def done(day,last,spy_d): I.mark(s,day,last,spy_d)
    for d in days: I.process_day(s,d,px,notes,done)
    return s
def stats(s,label):
    sells=[t for t in s["trades"] if t["side"]=="SELL"]; n=len(sells)
    if not n: print(label,"no trades"); return None
    pls=[t["pl"] for t in sells]; wins=[p for p in pls if p>0]; loss=[p for p in pls if p<=0]
    eq=[e["eq"] for e in s["equity"]]; peak=I.START; dd=0
    for x in eq: peak=max(peak,x); dd=min(dd,x/peak-1)
    dr=[eq[i]/(eq[i-1] if i else I.START)-1 for i in range(len(eq))]
    sh=(st.mean(dr)/st.pstdev(dr)*(252**0.5)) if st.pstdev(dr)>0 else 0
    spy0=s["bench0"]; spy=s["bench"][-1]["c"]/spy0-1
    r=dict(label=label,trades=n,per_day=round(n/len(days),2),win=round(len(wins)/n*100,1),avg=round(st.mean(pls),1),exp_pct=round(st.mean(t["pl_pct"] for t in sells)*100,3),
      avg_win=round(st.mean(wins),1) if wins else 0,avg_loss=round(st.mean(loss),1) if loss else 0,pf=round(sum(wins)/-sum(loss),2) if loss and sum(loss)<0 else None,
      ret=round((eq[-1]/I.START-1)*100,2),maxdd=round(dd*100,2),sharpe=round(sh,2),spy=round(spy*100,2),
      exits={k:sum(k in t["reason"] for t in sells) for k in ("Stopped","target","Flat")})
    print(json.dumps(r)); return r
if os.environ.get("SKIPBASE"): sys.exit(0) if False else None
I.SLIP=float(os.environ.get("BT_SLIP","0.001"))
if os.environ.get("BT_MODE","base")=="base":
    base=run(); stats(base,f"ORB v1 slip {I.SLIP*100:.2f}%/side")
    byd={}
    for t in base["trades"]:
        if t["side"]=="SELL": byd[t["date"]]=byd.get(t["date"],0)+t["pl"]
    print("days with trades",len(byd),"profitable days",sum(v>0 for v in byd.values()))
else:
    seed=int(os.environ["BT_SEED"]); rnd=random.Random(seed)
    def rule(b,orh,orl,vr,vwap,rng):
        return 0.003<=rng<=0.025 and b["c"]>orl and rnd.random()<0.0045
    s_=run(rule); stats(s_,f"RANDOM seed {seed} slip {I.SLIP*100:.2f}%/side")
