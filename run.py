"""Daily entry point (after US close). Plumbing only for now: marks the portfolio to market, applies
exits, and calls strategy.scan() for new entries once the strategy is approved."""
import os, sys, json, html, datetime as dt, urllib.request, urllib.parse
import data, ledger, journal
try: import strategy
except ImportError: strategy=None

def tg(text):
    tok=os.environ.get("TELEGRAM_TOKEN"); cid=os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not cid: print(text); return
    chunks=[]; cur=""
    for blk in text.split("\n\n"):
        if len(cur)+len(blk)+2>3800: chunks.append(cur); cur=""
        cur+=("\n\n" if cur else "")+blk
    chunks.append(cur)
    for c in chunks:
        urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage",
            data=urllib.parse.urlencode(dict(chat_id=cid,text=c,parse_mode="HTML",disable_web_page_preview="true")).encode()),timeout=30).read()

E=html.escape
def money(x): return f"${x:,.2f}"
def block(n,equity):
    k=n["kind"]; sym=E(n["sym"]); L=[]
    why=n.get("why","")
    head,_,detail=why.partition(": ")
    if k in ("QUEUE","BUY"):
        L.append(f"<b>{sym}</b>  {'buy at tomorrow open' if k=='QUEUE' else 'bought'}")
        L.append(f"Setup: {E(head if detail else why)}")
        if n.get("px"): L.append(f"{'Close' if k=='QUEUE' else 'Price'}: {money(n['px'])}")
        px=n.get("px")
        if px:
            st=n.get("stop") or px*0.92
            L.append(f"Stop: about {money(st)} ({(st/px-1)*100:+.0f}%)")
        L.append(f"Size: about ${equity*0.08:,.0f} (8% of equity)")
        if detail: L.append(f"Signals: {E(detail)}")
        if n.get("fund"): L.append(f"Fundamentals: {E(n['fund'])}")
        if n.get("thesis"): L.append(f"Thesis: {E(n['thesis'])}")
        else: L.append("Review: rules only, no news check")
    else:
        L.append(f"<b>{sym}</b>  {'sold' if k=='SELL' else 'stopped out'}")
        L.append(f"Price: {money(n['px'])}")
        L.append(f"P/L: {'+' if n['pl']>=0 else '-'}${abs(n['pl']):,.0f}")
        L.append(f"Reason: {E(why)}")
    return "\n".join(L)
def compose(today,sm,notes,journal_url):
    L=[f"<b>Paper trading, {E(today)}</b>",
       f"Equity: <b>${sm['equity']:,.0f}</b> ({sm['ret']*100:+.2f}%)",
       f"S&amp;P 500 (SPY): {sm['spy']*100:+.2f}%",
       f"Open positions: {sm['open']}"]
    out=["\n".join(L)]
    groups=[("Queued for next open",[n for n in notes if n["kind"]=="QUEUE"]),("Bought today",[n for n in notes if n["kind"]=="BUY"]),("Sold today",[n for n in notes if n["kind"] in("SELL","STOP")])]
    for title,items in groups:
        if items:
            out.append(f"<b>{title}</b>")
            out+= [block(n,sm["equity"]) for n in items]
    if dt.date.fromisoformat(today).weekday()==4:
        wr=sm.get("win_rate")
        out.append("<b>Weekly scorecard</b>\n"+f"Return: {sm['ret']*100:+.2f}% vs SPY {sm['spy']*100:+.2f}%\nClosed trades: {sm['closed']}\nWin rate: {'n/a yet' if wr is None else format(wr*100,'.0f')+'%'}\nWorst drawdown: {sm['max_dd']*100:.1f}%")
    if not notes: out.append("No new trades today.")
    out.append(f'<a href="{journal_url}">Full journal</a>')
    return "\n\n".join(out)

BOOK2_FILE="state10.json"; BOOK2_STOP=0.10
BOOK3_FILE="state_trend.json"
BOOK2_POS=0.064   # same dollar risk as the main book: 8% of equity x 8% stop, at a 10% stop = 6.4% of equity
def block2(n):
    k=n["kind"]; sym=E(n["sym"])
    if k in ("QUEUE","BUY"):
        L=[f"<b>{sym}</b>  {'buy at tomorrow open' if k=='QUEUE' else 'bought'}"]
        if n.get("px"): L.append(f"{'Close' if k=='QUEUE' else 'Price'}: {money(n['px'])}")
        px=n.get("px")
        if px:
            st=n.get("stop") or px*(1-BOOK2_STOP)
            L.append(f"Stop: about {money(st)} ({(st/px-1)*100:+.0f}%)")
        return "\n".join(L)
    L=[f"<b>{sym}</b>  {'sold' if k=='SELL' else 'stopped out'}",f"Price: {money(n['px'])}",f"P/L: {'+' if n['pl']>=0 else '-'}${abs(n['pl']):,.0f}"]
    return "\n".join(L)
def compose2(today,sm,notes):
    L=[f"<b>10% stop test book, {E(today)}</b>",
       f"Equity: <b>${sm['equity']:,.0f}</b> ({sm['ret']*100:+.2f}%)",
       f"S&amp;P 500 (SPY): {sm['spy']*100:+.2f}%",
       f"Open positions: {sm['open']}"]
    out=["\n".join(L)]
    for n in notes:
        if n["kind"] in ("QUEUE","BUY","SELL","STOP"): out.append(block2(n))
    if not notes: out.append("No new trades today.")
    return "\n\n".join(out)

def main():
    s=ledger.load()
    spy=data.bars("SPY","1y")
    if not spy: print("no SPY data, abort"); sys.exit(0)
    today=spy[-1]["d"]
    if s["last_run"]==today: print("already ran for",today); return
    extra=[]
    if os.path.exists(BOOK2_FILE):
        try:
            s2=json.load(open(BOOK2_FILE)); extra=list(s2.get("positions",{}))+[o["sym"] for o in s2.get("pending",[])]
        except Exception: extra=[]
    syms=list(dict.fromkeys(list(s["positions"])+[o["sym"] for o in s.get("pending",[])]+extra+(data.universe() if strategy else [])))
    px=data.fetch_all(syms) if syms else {}
    last={k:v[-1]["c"] for k,v in px.items()}
    notes=[]
    if strategy:
        notes=strategy.step(s,px,spy,today)    # entries/exits/reasons, mutates ledger
    eq=ledger.mark(s,today,last,spy[-1]["c"]); s["last_run"]=today; ledger.save(s)
    sm=ledger.summary(s)
    msg=compose(today,sm,notes,"https://ayman-jobagent.github.io/paper-trader/")
    # second book: identical rules, a 10% stop instead of 8%, sized to the same dollar risk
    sm2=None; notes2=[]
    if strategy:
        try:
            ledger.FILE=BOOK2_FILE
            s2=ledger.load()
            if s2.get("last_run")!=today:
                notes2=strategy.step(s2,px,spy,today,stop_pct=BOOK2_STOP,pos_pct=BOOK2_POS)
                ledger.mark(s2,today,last,spy[-1]["c"]); s2["last_run"]=today; ledger.save(s2)
            sm2=ledger.summary(s2)
        except Exception as e:
            print("10% book failed",type(e).__name__,e)
        finally:
            ledger.FILE="state.json"
    # third book: the 200-day trend rule (stocks and crypto, top 3 by 6-month momentum)
    notes3=[]
    try:
        import trend
        ledger.FILE=BOOK3_FILE
        s3=ledger.load()
        if s3.get("last_run")!=today:
            px3=data.fetch_all(trend.UNIVERSE,rng="2y")
            notes3=trend.step(s3,px3,today)
            ledger.mark(s3,today,{k:v[-1]["c"] for k,v in px3.items()},spy[-1]["c"])
            s3["last_run"]=today; ledger.save(s3)
        print("trend book:",len(notes3),"fills,",len(s3.get("pending",[])),"queued")
    except Exception as e:
        print("trend book failed",type(e).__name__,e)
    finally:
        ledger.FILE="state.json"
    journal.main()
    tg(msg)
    if sm2 and (notes2 or dt.date.fromisoformat(today).weekday()==4):
        try: tg(compose2(today,sm2,notes2))
        except Exception as e: print("10% book telegram failed",type(e).__name__)
if __name__=="__main__": main()
