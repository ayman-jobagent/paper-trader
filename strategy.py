"""Swing book. Daily bars, run after the US close. Orders queued tonight fill at tomorrow's open.
Rules find candidates and set risk; fundamentals and news are checked; the LLM writes the thesis and may veto."""
import statistics, json, datetime as dt
import ledger, research, data

MAX_POS=10; POS_PCT=0.08; STOP_PCT=0.08; TRAIL=0.10; MIN_DOLLAR_VOL=30e6; MAX_NEW=3
EARN_SKIP_DAYS=7   # do not open a name that reports within this many calendar days
EARN_EXIT_DAYS=2   # exit a holding this many calendar days before its report

def sma(c,n): return sum(c[-n:])/n
def rsi(c,n=14):
    g=[max(c[i]-c[i-1],0) for i in range(-n,0)]; l=[max(c[i-1]-c[i],0) for i in range(-n,0)]
    ag,al=sum(g)/n,sum(l)/n
    return 100 if al==0 else 100-100/(1+ag/al)

def signal(b,spy_c):
    c=[x["c"] for x in b]; v=[x["v"] for x in b]
    if len(c)<210: return None
    px=c[-1]; s50,s200=sma(c,50),sma(c,200)
    dv=sum(c[i]*v[i] for i in range(-20,0))/20
    if dv<MIN_DOLLAR_VOL or px<10: return None
    r3=c[-1]/c[-64]-1; r3s=spy_c[-1]/spy_c[-64]-1; rs=r3-r3s
    hi55=max(x["h"] for x in b[-56:-1]); volx=v[-1]/max(1,sum(v[-21:-1])/20)
    setup=None
    if px>s50>s200 and px>=0.99*hi55 and volx>=1.2 and rs>0.03:
        setup=f"breakout: closed within 1% of its 55-day high on {volx:.1f}x average volume, 3-month return {r3*100:+.0f}% ({rs*100:+.0f}% vs SPY)"
        score=2+rs+0.2*min(volx,3)
    elif px>s200 and s50>s200 and rsi(c)<40 and px>0.9*s50 and rs>-0.02:
        setup=f"pullback in an uptrend: RSI {rsi(c):.0f}, above the 200-day average, still near the 50-day, 3-month return {r3*100:+.0f}% ({rs*100:+.0f}% vs SPY)"
        score=1+rs+(40-rsi(c))/100
    if not setup: return None
    return dict(setup=setup,score=score,px=px)

def fmt(f):
    if not f: return "fundamentals: n/a"
    p=[]
    if "rev_growth" in f: p.append(f"revenue growth {f['rev_growth']*100:+.0f}% (last fiscal year)")
    if "net_margin" in f: p.append(f"net margin {f['net_margin']*100:.0f}%")
    if "pe" in f and f["pe"]>0.5: p.append(f"P/E {f['pe']:.0f}")
    if "ps" in f and f["ps"]>0.05: p.append(f"P/S {f['ps']:.1f}")
    if "debt_eq" in f: p.append(f"debt/equity {f['debt_eq']:.2f}")
    return ", ".join(p) or "fundamentals: n/a"

def quality_ok(f):
    if not f: return True    # no data: do not block, say so in the thesis
    if f.get("rev_growth",0)<-0.05: return False
    if f.get("net_margin",0)<0 and f.get("rev_growth",0)<0.15: return False
    return True

def step(s,px,spy,today,stop_pct=None,pos_pct=None):
    stop_pct=STOP_PCT if stop_pct is None else stop_pct   # a second book can run the same rules with a different stop
    pos_pct=POS_PCT if pos_pct is None else pos_pct
    notes=[]; last={k:v[-1]["c"] for k,v in px.items()}
    # earnings calendar: never open or hold through a report
    try: earn=data.earnings_dates(list(s["positions"]))
    except Exception as e: earn={}; print("earnings calendar failed",type(e).__name__)
    def days_to(sym):
        e=earn.get(sym)
        if not e: return None
        try: return (dt.date.fromisoformat(e)-dt.date.fromisoformat(today)).days
        except Exception: return None
    # 1. fill orders queued on the previous run at today's open
    pend=s.get("pending",[]); s["pending"]=[]
    for o in pend:
        b=px.get(o["sym"]); 
        if not b or b[-1]["d"]!=today: s["pending"].append(o); continue
        op=b[-1]["o"]
        if o["side"]=="BUY":
            if len(s["positions"])>=MAX_POS or o["sym"] in s["positions"]: continue
            eq=ledger.equity(s,last)
            if ledger.buy(s,o["sym"],op,min(eq*pos_pct,s["cash"]),today,o["reason"],stop_pct):
                notes.append(dict(kind="BUY",sym=o["sym"],px=op,why=o.get("setup",""),thesis=o.get("thesis",""),fund=o.get("fund",""),stop=s["positions"][o["sym"]]["stop"] if o["sym"] in s["positions"] else None))
        else:
            pl=ledger.sell(s,o["sym"],op,today,o["reason"])
            if pl is not None: notes.append(dict(kind="SELL",sym=o["sym"],px=op,why=o["reason"],pl=pl))
    # 2. stops on today's bar, then trend exits for tomorrow
    for sym,p in list(s["positions"].items()):
        b=px.get(sym)
        if not b or b[-1]["d"]!=today: continue
        bar=b[-1]
        if bar["l"]<=p["stop"]:   # test the stop as it stood at the open, before today's high can raise it
            fill=ledger.stop_fill(bar,p["stop"])
            pl=ledger.sell(s,sym,fill,today,"stop hit (trailing 10% from the high, initial 8%)")
            notes.append(dict(kind="STOP",sym=sym,px=fill,why="stop hit",pl=pl))
        else:
            p["high"]=max(p["high"],bar["h"]); p["stop"]=max(p["stop"],p["high"]*(1-TRAIL))
            de=days_to(sym); queued=False
            if de is not None and 0<de<=EARN_EXIT_DAYS:
                s["pending"].append(dict(side="SELL",sym=sym,reason=f"earnings {earn[sym]}: selling before the report so the book is not exposed to the gap"))
                queued=True
            c=[x["c"] for x in b]
            if not queued and len(c)>=50 and c[-1]<sma(c,50)*0.98: s["pending"].append(dict(side="SELL",sym=sym,reason="closed more than 2% under the 50-day average, trend broken"))
    # 3. new candidates
    slots=MAX_POS-len(s["positions"])-sum(1 for o in s["pending"] if o["side"]=="BUY")
    if slots<=0: return notes
    spy_c=[x["c"] for x in spy]; cands=[]
    for sym,b in px.items():
        if sym in s["positions"] or b[-1]["d"]!=today: continue
        de=days_to(sym)
        if de is not None and 0<=de<=EARN_SKIP_DAYS:
            print(f"skip {sym}: earnings {earn[sym]} inside the {EARN_SKIP_DAYS}-day window"); continue
        g=signal(b,spy_c)
        if g: cands.append((sym,g))
    cands.sort(key=lambda x:-x[1]["score"]); short=cands[:10]
    try: earn.update(data.earnings_dates([x[0] for x in short]))
    except Exception: pass
    pack=[]
    for sym,g in short:
        f=research.fundamentals(sym,g["px"])
        if not quality_ok(f): continue
        pack.append(dict(sym=sym,setup=g["setup"],fund=fmt(f),px=g["px"],earnings=(f"reports {earn[sym]}" if sym in earn else "no earnings date published"),news=research.news(sym,4)))
        if len(pack)>=6: break
    if not pack: return notes
    n_pick=min(slots,MAX_NEW)
    out=research.llm(json.dumps(dict(candidates=pack,slots=n_pick)),
        system="You are the analyst for a paper-trading swing book (US stocks, holding days to weeks). For each candidate you get a rule-based technical setup, basic fundamentals and recent headlines. "
               f"Pick at most {n_pick} to buy. Veto a candidate if the headlines show a serious problem (fraud, guidance cut, lawsuit, downgrade wave) or the fundamentals clash with the setup. Note any upcoming earnings date given. "
               'Reply as JSON: {"picks":[{"sym":"X","thesis":"2-3 plain sentences: why this setup, what the fundamentals and news say, what would prove it wrong"}],"vetoed":[{"sym":"Y","why":"..."}]}. Use only the data given.')
    if out and isinstance(out.get("picks"),list):
        valid={p["sym"]:p for p in pack}
        for pk in out["picks"][:n_pick]:
            p=valid.get(pk.get("sym"))
            if p and pk.get("thesis"):
                s["pending"].append(dict(side="BUY",sym=p["sym"],reason=f"{p['setup']}. {p['fund']}. "+pk["thesis"],setup=p["setup"],fund=p["fund"],thesis=pk["thesis"],px=p["px"]))
    else:   # no LLM: rules only, say so
        for p in pack[:n_pick]:
            s["pending"].append(dict(side="BUY",sym=p["sym"],reason=f"{p['setup']}. {p['fund']}. (rules only, no news review)",setup=p["setup"],fund=p["fund"],thesis="",px=p["px"]))
    for o in s["pending"]:
        if o["side"]=="BUY" and "queued" not in o:
            o["queued"]=today; notes.append(dict(kind="QUEUE",sym=o["sym"],px=o.get("px"),why=o.get("setup",""),thesis=o.get("thesis",""),fund=o.get("fund","")))
    return notes
