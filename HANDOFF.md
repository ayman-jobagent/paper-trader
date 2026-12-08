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
- Current swing state: 3 buys queued Dec 7 night, filling Dec 8 US open: WST, ACGL, MDT.

## Schedules
- .github/workflows/trade.yml: cron "45 21 * * 1-5" (UTC), after the US close. GitHub cron is unreliable; on Dec 7 it ran about 1 h late (22:40 UTC) and still succeeded. Watch drift, and make sure the run fills the queued orders correctly even when late.
- .github/workflows/resend.yml: manual resend of the picks and a how-it-works message.

## Secrets
- Repo secrets (names only): TELEGRAM_TOKEN, TELEGRAM_CHAT_ID. LLM_API_KEY is NOT set. Without it the picks say "rules only, no news review".
- GitHub dummy account ayman-jobagent; vault item "GitHub login (aymanmostafa.re)" (sudo confirm-access step).
- Groq console (console.groq.com/keys): the Groq key "job-chat bot 2" is used by the job-chat repo, KEEP it. Unused keys to delete: "paper-trader", "paper-trader-2" and "ptr3". The console hangs on config-h; use config-c (signed in to Groq).
- Nothing secret is in the repo or in memory.

## Pending work
1. Intraday book: separate state_intraday.json, 5-minute bars, flat at the close, labelled "delayed free data", own P&L, own section in Telegram and journal.
2. Earnings-date avoidance (skip or exit before earnings).
3. LLM key for news review: create a Groq key on config-c, set as repo secret LLM_API_KEY (via the web editor settings page), confirm the next run's picks mention news review.
4. Delete the 3 unused Groq keys above.
5. Check that the first fills show in the next Telegram summary, and that the Friday scorecard works.
6. __pycache__ got committed once; remove it and add a .gitignore.

## Gotchas
- Files are pushed via the GitHub web editor (no git credentials in the sandbox). Nested paths: open /new/main/<folder> and type only the file name. Raw/API reads can be cached a minute.
- The earlier public repo was deleted and recreated at 1:05 AM Dec 8 after a privacy flip-flop. Ayman's final word (1:04 AM): repo stays public, Pages stays on, no personal identifiers.
- Telegram parse mode is HTML; escape user text.
- First run (manual, 21:11 UTC Dec 7): https://github.com/ayman-jobagent/paper-trader/actions/runs/47920025347
