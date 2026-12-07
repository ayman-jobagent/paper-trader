"""Daily entry point (after US close). Plumbing only for now: marks the portfolio to market, applies
exits, and calls strategy.scan() for new entries once the strategy is approved."""
import os, sys, json, urllib.request, urllib.parse
import data, ledger, journal
try: import strategy
except ImportError: strategy=None

def tg(text):
    tok=os.environ.get("TELEGRAM_TOKEN"); cid=os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not cid: print(text); return
    urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage",
        data=urllib.parse.urlencode(dict(chat_id=cid,text=text[:4000])).encode()),timeout=30).read()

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
    msg=f"[Trading] {today} paper portfolio\nEquity ${sm['equity']:,.0f} ({sm['ret']*100:+.2f}%) vs SPY {sm['spy']*100:+.2f}% | open {sm['open']}"
    if notes: msg+="\n"+"\n".join(notes)
    journal.main()
    tg(msg)
if __name__=="__main__": main()
