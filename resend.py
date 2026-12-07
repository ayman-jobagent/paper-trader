"""One-off: resend the queued picks in the clean format, plus a short how-it-works note."""
import run, data, ledger
s=ledger.load(); sm=ledger.summary(s)
notes=[]
for o in s.get("pending",[]):
    if o["side"]!="BUY": continue
    parts=o["reason"].split(". ")
    b=data.bars(o["sym"],"3mo")
    px=b[-1]["c"] if b else None
    notes.append(dict(kind="QUEUE",sym=o["sym"],px=px,why=o.get("setup") or parts[0],fund=o.get("fund") or (parts[1] if len(parts)>1 else ""),thesis=o.get("thesis") or ("" if "rules only" in o["reason"] else ". ".join(parts[2:]))))
run.tg(run.compose(s["last_run"],sm,notes,"https://ayman-jobagent.github.io/paper-trader/"))
run.tg("""<b>How this works</b>

This is a paper-money test: $100,000 of virtual cash, stocks only. No real money, no broker.

<b>What I send you</b>
After the US market closes (about 1:00-1:45 AM Dubai, Mon-Fri): a summary and any new picks, each with its reason.
Picks are bought at the next US open (5:30 PM Dubai). The next summary confirms the fill, or shows a stop or sale.
Fridays: a weekly scorecard (return vs the S&amp;P 500, win rate, closed trades).

<b>What you do</b>
Nothing. You do not need to reply. This chat only receives.

<b>Journal</b>
Every pick, its reason, and the running results are on the journal page. It updates itself after each run:
https://ayman-jobagent.github.io/paper-trader/""")
