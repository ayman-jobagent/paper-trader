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

def main():
    s=ledger.load()
    spy=data.bars("SPY","1y")
    if not spy: print("no SPY data, abort"); sys.exit(0)
    today=spy[-1]["d"]
    if s["last_run"]==today: print("already ran for",today); return
    syms=list(dict.fromkeys(list(s["positions"])+[o["sym"] for o in s.get("pending",[])]+(data.universe() if strategy else [])))
    px=data.fetch_all(syms) if syms else {}
    last={k:v[-1]["c"] for k,v in px.items()}
    notes=[]
    if strategy:
        notes=strategy.step(s,px,spy,today)    # entries/exits/reasons, mutates ledger
    eq=ledger.mark(s,today,last,spy[-1]["c"]); s["last_run"]=today; ledger.save(s)
    sm=ledger.summary(s)
    msg=compose(today,sm,notes,"https://ayman-jobagent.github.io/paper-trader/")
    journal.main()
    tg(msg)
if __name__=="__main__": main()
