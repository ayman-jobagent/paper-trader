"""Builds docs/index.html (GitHub Pages) from the ledger files. One entry per trade, with its reason."""
import json, os, html
NOTES={"state_trend.json":"The rule: hold only while the daily close is above the 200-day simple moving average, exit on the first close below it, and pick the top 3 by 6-month price return from a universe frozen on 2026-12-16: the 100 largest S&P 500 companies by market cap on that date, plus BTC and ETH. The list is not ranked on returns and is not re-picked. One third of equity per position. Orders queue at a close and fill at the next session's close, and the 200-day average is also the position's stop level.","state10.json":"The stop trails 10% under the running high: it starts 10% under the entry and only moves up, so it is a stop trigger distance rather than a loss cap. A gap can fill well below it."}
BOOKS=[("Swing book (daily, main engine)","state.json"),("Swing book, 10% trailing stop (test, same rules, same dollar risk)","state10.json"),("Trend rule book (200-day average, top 3 by 6-month momentum)","state_trend.json"),("Intraday book (delayed free data, indicative only)","state_intraday.json")]
START=100000.0
def esc(x): return html.escape(str(x))
def curve(eq,bench):
    if len(eq)<2: return "<p class=m>The equity curve appears after the second trading day.</p>"
    w,h=720,200; n=len(eq)
    e=[p["eq"]/START for p in eq]; b0=bench[0]["c"]; b=[p["c"]/b0 for p in bench]
    lo=min(e+b)*0.995; hi=max(e+b)*1.005
    def pts(v): return " ".join(f"{i*w/(n-1):.1f},{h-(x-lo)/(hi-lo)*h:.1f}" for i,x in enumerate(v))
    return f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:720px"><polyline fill="none" stroke="#999" stroke-width="2" points="{pts(b)}"/><polyline fill="none" stroke="#0a7" stroke-width="2.5" points="{pts(e)}"/></svg><p class=m><span style="color:#0a7">green: paper portfolio</span> &nbsp; <span style="color:#999">grey: SPY (market)</span></p>'
def book(title,f):
    if not os.path.exists(f): return f"<h2>{esc(title)}</h2><p class=m>Not started yet.</p>"
    s=json.load(open(f)); tr=s["trades"]
    buys={}; rows=[]; wins=0; closed=0
    for t in tr:
        if t["side"]=="BUY": buys[t["sym"]]=t
        else:
            b=buys.pop(t["sym"],None); closed+=1; wins+= t.get("pl",0)>0
            rows.append((t["date"],t["sym"],b,t,wins/closed,closed))
    eq=s["equity"][-1]["eq"] if s["equity"] else START; ret=eq/START-1
    spy=(s["bench"][-1]["c"]/s.get("bench0",s["bench"][0]["c"])-1) if s["bench"] else 0
    out=[f"<h2>{esc(title)}</h2>"]+([f'<p class=m>{esc(NOTES[f])}</p>'] if f in NOTES else [])+[f'<div class=k><b>${eq:,.0f}</b> equity<br><span class=m>{ret*100:+.2f}% since start</span></div><div class=k><b>{spy*100:+.2f}%</b> SPY<br><span class=m>same period</span></div><div class=k><b>{(str(round(wins/closed*100))+"%") if closed else "n/a"}</b> win rate<br><span class=m>{closed} closed trades</span></div><div class=k><b>{len(s["positions"])}</b> open positions</div>',curve(s["equity"],s["bench"])]
    if f=="state_trend.json" and s.get("hindsight"):
        h=s["hindsight"]; picks=", ".join(f'{p["sym"]} {p["ret6"]*100:+.1f}%' for p in h["picks"])
        out.append(f'<p class=m>Hindsight comparison ({esc(h["date"])}): the original hand-picked twelve would hold {esc(picks)} today. Kept only to show the selection bias; it is not a book and nothing trades on it.</p>')
    if s["positions"]:
        out.append("<h3>Open positions</h3>")
        for sym,p in s["positions"].items():
            out.append(f'<div class=e><b>{esc(sym)}</b> bought {esc(p["entry_date"])} @ {p["entry"]:.2f} x {p["shares"]}, stop {p["stop"]:.2f}<br><span class=m>{esc(p["reason"])}</span></div>')
    if s.get("pending"):
        out.append("<h3>Queued for the next open</h3>")
        for o in s["pending"]: out.append(f'<div class=e><b>{esc(o.get("side","BUY"))} {esc(o["sym"])}</b><br><span class=m>{esc(o["reason"])}</span></div>')
    out.append("<h3>Closed trades</h3>")
    if not rows: out.append("<p class=m>None yet.</p>")
    for d,sym,b,t,wr,n in reversed(rows):
        col="#0a7" if t.get("pl",0)>0 else "#c33"
        ent=f'bought {esc(b["date"])} @ {b["price"]:.2f}' if b else ""
        out.append(f'<div class=e><b>{esc(sym)}</b> {ent}, sold {esc(t["date"])} @ {t["price"]:.2f} <b style="color:{col}">{t.get("pl",0):+,.0f} ({t.get("pl_pct",0)*100:+.1f}%)</b> <span class=m>win rate after this trade: {wr*100:.0f}% ({n} closed)</span><br><span class=m>Why in: {esc(b["reason"]) if b else ""}</span><br><span class=m>Why out: {esc(t["reason"])}</span></div>')
    return "\n".join(out)
def main():
    os.makedirs("docs",exist_ok=True)
    css="body{font:15px/1.45 system-ui,sans-serif;max-width:760px;margin:24px auto;padding:0 14px;color:#222}.k{display:inline-block;margin:0 18px 8px 0}.k b{font-size:20px}.m{color:#666;font-size:13px}.e{border-top:1px solid #eee;padding:8px 0}h2{margin-top:34px}"
    body="".join(book(t,f) for t,f in BOOKS)
    open("docs/index.html","w").write(f'<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Paper trading journal</title><style>{css}</style><h1>Paper trading journal</h1><p class=m>Virtual money only. No real trades. Every entry shows the reason it was made. Results over a few weeks prove little.</p><p class=m>Known bias: the two swing books screen the current S&amp;P 500 membership list, and free data cannot give point-in-time membership, so names that were later dropped from the index are missing. Read their results with that in mind.</p>{body}')
if __name__=="__main__": main()
