# HANDOFF: paper trader (repo ayman-jobagent/paper-trader, public)

Written Dec 8 2026 by the first task agent (expired 6:43 PM Dubai). Owner: Ayman. Parent agent: Main. Main todo: todo-01M98VCBYMH5ZJW2NP6DXZY1N3.

## Rules (from the user)
- Paper money only. No broker, no real orders, ever. Stocks only. $100k per book, benchmark SPY.
- Every pick needs a stated reason.
- Two books: swing (main engine) and a separate intraday book labelled "delayed free data" with its own P&L.
- Journal is public on GitHub Pages (he approved). No personal identifiers anywhere in the repo (User-Agent uses bot-admin@example.org).
- Telegram output (bot @Ayman_job_bot, same bot as the job digest) must be mobile-readable: one block per item, bold header, short lines, key numbers on their own lines, blank line between blocks, no raw JSON. No "[Trading]" prefix needed; keep headers clean.
- Never use partial same-day bars in data.

## Architecture
- data.py: free market data (daily bars, delayed). ledger.py: positions, orders, fills, P&L. research.py: signals and news/filings lookups (SEC EDGAR needs a descriptive Mozilla/5.0 User-Agent with a contact; example.org form works). strategy.py: swing rules and picks with reasons. journal.py: builds docs/ pages. run.py: daily run, composes the Telegram message in HTML blocks, Friday weekly scorecard. resend.py: resends the picks in clean format. state.json: the swing book state. docs/: GitHub Pages journal (main branch, /docs): https://ayman-jobagent.github.io/paper-trader/
- Orders queue at the close and fill at the next US open.
- Earnings guard (Dec 9): strategy.step() fetches earnings dates for the holdings and for the top 10 candidates only (about 20 Yahoo calls), passes the date to the LLM in the candidate pack, and never blocks a pick when the date is unknown.
- Second swing book (Dec 10, user request): run.py runs the same strategy.step() a second time against state10.json with a 10% stop and 6.4% of equity per position, so dollar risk per trade equals the main book (8% notional x 8% stop = 0.64% of equity). Same entry rules, same $100k start, same earnings guard. The main book stays at 8%. Journal section: "Swing book, 10% stop (test, same rules, same dollar risk)". It sends its own short Telegram message only on days it trades, plus Fridays, to keep his phone quiet.
- Current swing state: 3 buys queued Dec 7 night, filling Dec 8 US open: WST, ACGL, MDT.

## Schedules
- .github/workflows/trade.yml: cron "45 21 * * 1-5" (UTC), after the US close. GitHub cron is unreliable; on Dec 7 it ran about 1 h late (22:40 UTC) and still succeeded. Watch drift, and make sure the run fills the queued orders correctly even when late.
- .github/workflows/resend.yml: manual resend of the picks and a how-it-works message.
- .github/workflows/intraday.yml: intraday book, cron "*/10 14-21 * * 1-5" UTC. GitHub throttles this in practice: Dec 8 gave 9 runs (about hourly), Dec 9 gave one scheduled run at 15:34 UTC and none between 14:00 and 16:30. The bar replay keeps the day's trades and P&L correct when runs are sparse, so throttling costs timely Telegram alerts, not accuracy. Dispatch manually from the workflow page when the book needs to catch up inside a session.

## Secrets
- Repo secrets (names only): TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, LLM_API_KEY (set Dec 9, Groq key "paper-trader-llm"). Without a working LLM_API_KEY the picks say "rules only, no news review".
- GitHub dummy account ayman-jobagent; vault item "GitHub login (aymanmostafa.re)" (sudo confirm-access step).
- Groq console (console.groq.com/keys): the Groq key "job-chat bot 2" is used by the job-chat repo, KEEP it. Unused keys to delete: "paper-trader", "paper-trader-2" and "ptr3". The console hangs on config-h; use config-c (signed in to Groq).
- Nothing secret is in the repo or in memory.

## Intraday book (built Dec 8, v1, rules only)
Files: intraday.py, .github/workflows/intraday.yml, state_intraday.json (created on the first live run). The journal (journal.py BOOKS list) already shows it as "Intraday book (delayed free data, indicative only)".
- Strategy: long-only opening-range breakout on 90 liquid large caps (first 90 of data.FALLBACK) plus SPY as the market filter. OR = first 30 min (09:30-10:00 ET). Entry signal at a bar close 10:00-15:25 ET: close above OR high (but within 1.2%), above day VWAP, bar volume >= 1.5x the day's average bar, OR range 0.3-2.5% of price, SPY above its own VWAP. Fill at the NEXT bar open +0.1% slippage. Stop = OR low (skip if >1.5% away). Target 2R (stop checked first within a bar). All positions are closed at the 15:50 ET bar open. Risk 0.5% of equity per trade, notional cap 20%, max 5 open, max 8 entries a day, one entry per symbol per day, no new entries once the day is down 1.5%. $100k paper cash, no shorting.
- Data: Yahoo 5-minute bars (range=5d), complete bars only. Each run replays all complete bars after state["last_bar"], so late or skipped cron runs catch up. A fresh state starts with today only (set REPLAY=1 to replay 5 days, DRYRUN=1 to avoid writes/Telegram, INTRADAY_FILE=path to use a scratch state).
- Schedule: cron "*/10 14-21 * * 1-5" UTC (valid for US standard time, 09:30-16:00 ET = 14:30-21:00 UTC). When US daylight time starts (second Sunday of March) change it to 13-20. GitHub cron is unreliable; expect gaps, which the catch-up logic handles. A run after 21:00 UTC is needed to record the day's close.
- Telegram: one message per run that has trades (bold header, one block per buy/close), and an "Intraday close" summary once per day. Journal rebuild runs at the end of each workflow and is committed.
- Dry-run replay on real bars Dec 1-7 (superseded by the audit below) (paper, not live): 11 entries across 3 trading days, 11 closes, equity +0.34%. SPY fell on Dec 4 and Dec 7, so the SPY-above-VWAP filter correctly skipped those days. This is a plumbing/logic test, NOT evidence the strategy works. Judge it only after weeks of live data.
- NOT verified live yet: the first live session starts Dec 8 14:30 UTC (6:30 PM Dubai), after the building agent expired. The operator must open the first intraday workflow run and the state_intraday.json commit, and check the Telegram message format.
- Known risks: intraday.yml and the swing workflow can both rebuild docs/index.html around 21:40-21:50 UTC (rebase conflict possible; re-run the workflow or re-run journal.main()). Yahoo 5m data can lag or have gaps. A 16:00 bar can appear; handled.
- Ideas for v2: short side, earnings-day skip, per-symbol gap filter, trailing stop, log skipped signals in the journal.

## Intraday audit (Dec 8, before go-live)
Files: test_intraday.py (14 synthetic checks, run `python test_intraday.py`), backtest_intraday.py (60 days of Yahoo 5m bars; env BT_MODE=base|rand, BT_SEED, BT_SLIP; needs ~40 s per run, caches data in /tmp/bt.pkl).
Fixed during the audit: half-day sessions (flat at 12:50 ET, last entry 12:25 ET); safety net that closes any position still open at the last bar of the session (missing bar); a 3-minute wait after each bar ends so Yahoo finalises it before we act; an entry slot is refunded when a fill is skipped (stop too far).
Checked by synthetic tests, all pass: entry fills at the NEXT bar's open plus slippage (no look-ahead), nothing trades inside the opening range, stop fills at the stop, a gap below the stop fills at the worse open, 2R target, SPY filter blocks entries, half day, missing flat bar, duplicate run adds no trades, resume after a partial run equals one full pass. Holidays: no bars today means the run exits cleanly. DST: the replay design makes the cron window safe either way; US daylight time only shifts the open to 13:30 UTC, and bars before the first run are replayed.
Not covered: if a workflow run sends Telegram but fails to push state, the next run replays and can resend the same messages (rare). Yahoo can serve stale or gappy 5m data.
Backtest, 60 trading days (Sep 14 - Dec 7 2026), 88 symbols, SPY -5.0% over the period (a bad stretch for a long-only book):
- Slippage 0.10%/side (the book's setting): 186 trades, win rate 36%, avg win $87, avg loss -$97, profit factor 0.51, expectancy -0.16%/trade, return -5.69%, max drawdown -6.1%, 15 of 46 trading days profitable.
- Slippage 0.02%/side (realistic for these names): 200 trades, win 47.5%, profit factor 0.97, expectancy -0.007%/trade, return -0.30%, max drawdown -3.3%.
- Zero slippage: 203 trades, win 50.2%, PF 1.12, expectancy +0.03%/trade, return +1.15%, max drawdown -2.5%.
- Random entries (same engine, same SPY and range filters, same stop and exits): seed 1 return -2.32%, seed 2 return +1.01% at 0.02%/side. ORB sits inside that noise band.
- Exits: about 94% of trades end at the 15:50 flat, 6% stop out, almost none reach the 2R target. In practice it is a "buy a breakout, hold to the close" strategy.
Verdict: v1 shows NO measurable edge. Gross it is break-even and any realistic cost turns it slightly negative. It is safe to run live as a paper experiment (no real money, no broker) to collect data, but do not present it as proven or profitable and do not connect a broker on this evidence. Do not tune it on this 60-day sample (overfitting). Ideas worth testing with out-of-sample data: a tighter or ATR-based stop and a closer target, trailing exits, requiring a relative-strength rank, adding a short side, skipping earnings days.

## Pending work
1. (done, see above) Intraday book v1. Remaining: verify live, tune later.
2. (done Dec 9, operator) Earnings-date avoidance. data.earnings_date()/earnings_dates() read Yahoo's quoteSummary calendarEvents (crumb flow, no key needed; often an estimate). strategy.py skips new candidates reporting within EARN_SKIP_DAYS=7 calendar days, and queues a SELL for a holding whose report is EARN_EXIT_DAYS=2 or fewer days away (fills the next open, so the book is flat before the report). Unknown date means no guard and never blocks a pick. Nasdaq's calendar API 403s Python-urllib, so it is not used. Unit-checked for the exit/no-exit/unknown/failure paths.
3. (done Dec 9, operator) LLM key for news review: Groq key "paper-trader-llm" created on config-c and set as the repo secret LLM_API_KEY. CONFIRMED LIVE Dec 9 and Dec 10: new candidates carry a written thesis (setup, fundamentals, what would prove it wrong) and no entry says "rules only".
4. (done Dec 9, operator) Revoked the 3 unused Groq keys (paper-trader, paper-trader-2, ptr3), all never used. Kept "job-chat bot 2" and the new "paper-trader-llm".
5. First fills confirmed in the Dec 9 and Dec 10 runs (8% book and the 10% book). Still to check: the Friday scorecard block (first appears with the Dec 11 session run).
6. __pycache__ got committed once; remove it and add a .gitignore.
7. Compare the 8% and 10% stop books once both have a few weeks of trades. Report the difference in plain numbers; do not tune either book on a short sample.
8. Watch the same-day trend break. ADSK on Dec 10 was bought at the open and then closed more than 2% under its 50-day average, so a SELL was queued for the next open: a one-day round trip that pays slippage twice. Main, Dec 11: no rule change yet, log it and revisit if it repeats.
9. The 10% book is a 10% TRAILING stop, not a fixed 10% from entry: the shared TRAIL=0.10 pulls the stop to 10% under the running high, so its dollar risk runs 91-98% of the 8% book's on the same names. Main, Dec 11: leave it as is, it is a fair reading of the ask; the journal now says so on the page.

## Gotchas
- Files are pushed via the GitHub web editor (no git credentials in the sandbox). Nested paths: open /new/main/<folder> and type only the file name. Raw/API reads can be cached a minute.
- The earlier public repo was deleted and recreated at 1:05 AM Dec 8 after a privacy flip-flop. Ayman's final word (1:04 AM): repo stays public, Pages stays on, no personal identifiers.
- Telegram parse mode is HTML; escape user text.
- First run (manual, 21:11 UTC Dec 7): https://github.com/ayman-jobagent/paper-trader/actions/runs/47920025347
