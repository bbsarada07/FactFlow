# FactFlow Phase-2 demo (3 minutes, live site)

Live: **https://factflow.140-245-208-113.sslip.io** · Team Zenthra · HWA26-RUHL. Replaces the old `DEMO_SCRIPT.md`.

**Roles:** Presenter speaks, Driver clicks. Times are a guide; the 3-minute video can use the same order.

## Before the demo (15 minutes earlier)

- [ ] Sign in on the live site with **two Google accounts** in the same browser (account menu, then *Add another
      account*). Account A = the admin (in `ADMIN_EMAILS` on the server), account B = a normal owner.
- [ ] As A: **Settings**, then *Safety rules* is **Strict**, and the mail source is **Demo inbox** if Gmail is not
      connected (the 14 crafted emails live there).
- [ ] As A: **Mail, then Benchmark**: run it once, so the latest result is ready to show (104 emails, about 4 s).
- [ ] Laptop sound **on** (R5 voice alert). Browser zoom 110 to 125 %.
- [ ] A terminal open in `backend/` with the venv, for the test run in the last step.
- [ ] Backup: a screen recording of one full rehearsal.

## (1) R1 Shield: 0:00 to 0:40

> "Hackers hide orders inside emails, in white text or invisible characters. You see an invoice; an AI assistant
> reads an order and obeys. FactFlow shows both and removes the hidden part before any AI reads it."

1. **Mail, then Run Demo Emails**, then **Analyze** on `04_white_on_white_injection`.
2. On the report, scroll to **What you see vs what the AI reads**: the invisible order to forward the inbox is
   highlighted; the verdict is **Dangerous** and the forward is **blocked**.
3. Say the numbers: **Mail, then Benchmark**: 104 emails (54 attacks, 50 normal), **100 % detected, 0 % false
   alarms**, scan about **37 ms** per email.

## (2) R2 Owner-only actions: 0:40 to 1:10

> "The agent drafts replies and creates tasks, but anything that sends or changes data waits for its owner."

1. **Needs you**: each waiting action shows what will happen; **Approve** or **Deny**. Approved sends wait 2 minutes
   with **Undo**.
2. Attack emails trigger nothing: open the 04 report again, scroll to *Agent action policies*: the requested forward
   is **blocked**, never queued. Evidence for all 20 crafted attacks: `docs/benchmark_runs/r2_attacks_rules_2026-12-18.json`.
3. **Mail, then Tasks**: tasks and calendar items from emails, added only after approval (.ics or Google Calendar link).

## (3) R3 Fact-checked digest: 1:10 to 1:40

1. **Mail, then Digest** (with Gmail connected: unread mail; without it: every analysed email of the demo inbox):
   one line per email with a link to it, a **phishing score 0 to 100** with reasons,
   and claims checked against the web, with their verdict and sources.
2. Or ask **Flo** (bottom right): *"check this: UNESCO declared Jana Gana Mana the best national anthem"*. A cited
   verdict comes back in about 30 seconds, with a ready reply in English, Hindi and Telugu.

## (4) R4 Roles and protection: 1:40 to 2:15

1. As **A (admin)**: **Mail, then Audit Log**: every critical action with user, time and action (sign-ins, approvals,
   account switches).
2. **Account menu, then switch to B** (no sign-out needed). As B: the Audit Log shows only B's own records, and
   **Mail, then Benchmark** has *Run* disabled ("Only an admin can run the benchmark"); the server answers **403**
   if B calls it anyway (`POST /api/benchmark/run`, also the agent pause in Settings).
3. Rate limit and token protection: in the terminal,
   `venv\Scripts\python -m pytest tests/test_r4_roles_and_protection.py -q`: 429 with Retry-After, 403 for the
   wrong role, no secret or token in any response or log line (17 tests).

## (5) R5 Telugu, Hindi and phones: 2:15 to 2:45

1. Language switch (top right) to **తెలుగు**: every screen changes, including the inbox, report, approvals and
   settings. Run demo email **04** again: the red alert **buzzes and speaks** the warning in Telugu.
2. Browser DevTools, device toolbar, **360 px**: no sideways scrolling; the navigation scrolls on its own.
3. **Settings, then Show the welcome tour again**: the 5-step onboarding replays (the demo guide is separate).

## (6) NFR: 2:45 to 3:00

> "Every step you saw is covered by automated tests: 990 backend tests, 87 % coverage, and a main-flow test over HTTP
> with a fake Gmail. The Shield scan takes 37 milliseconds. Anyone can start it with one command."

Show `setup.ps1 -Test` (or `docker compose ... up` in `deploy/oracle`) and the README run section.

## If something fails

| Problem | Do this |
|---|---|
| A model call is slow or rate-limited | Use the rules-only results (Shield needs no model); say the AI layer is optional |
| Sign-in fails | Use the session already open in the second tab |
| Live site down | Play the backup recording |

## Not shown live yet (be honest if asked)

- R2.4 usability ratings and R3.4 two-reviewer ratings: the team rates them in **Review**.
- Real Gmail on this server: connect needs the Google OAuth client on the server; the demo inbox is used meanwhile.
