# Phase-2 audit (HackWithAditya 2026, team Zenthra, HWA26-RUHL)

Audit date: 2026-12-18. Branch `main` (Render auto-deploys `main`). Audited commit: `6763888`.
Method: the code, tests, data sets and the live deployment were read directly, not earlier summaries.
This file is updated as work lands; the status column always reflects evidence, not intent.

Statuses: COMPLETE AND VERIFIED · IMPLEMENTED BUT NOT VERIFIED · PARTIALLY IMPLEMENTED · NOT IMPLEMENTED · BLOCKED BY EXTERNAL DEPENDENCY

## Acceptance criteria at audit time

| # | Criterion | Status at audit | Evidence found | Missing work | Priority |
|---|---|---|---|---|---|
| R1.1 | Detect white text, zero-size font, zero-width chars, HTML comments, hidden alt text | COMPLETE AND VERIFIED | `backend/shield/hidden_content.py` HC-01..HC-12; benchmark cases per technique in `backend/data/benchmark/` (att_hc02_zero_font, att_hc03_white_on_white, att_hc05_html_comment_*, att_hc06_zero_width_spaces, att_hc08_img_alt_injection); run `3600b988` 54/54 detected | none for detection itself | - |
| R1.2 | Side-by-side "what you see vs what AI reads" | IMPLEMENTED BUT NOT VERIFIED | `frontend/components/shield/VisibleVsAiReads.js`, used on `/shield/report/[id]`; `shield/views.py` | check on the live site, make it plain for a non-technical judge | P1 |
| R1.3 | 50 malicious + 50 normal, detection >= 90 %, FP <= 5 % | PARTIALLY IMPLEMENTED | 54 attack / **35** benign cases; 100 % / 0 % (run `3600b988`) | 15 more realistic benign emails (written blind to the detectors); precision/recall report | P0 |
| R1.4 | Suspicious content removed before the agent reads the email | IMPLEMENTED BUT NOT VERIFIED | `services/mail_agent.py:320` gives the reply writer `visible_vs_raw.visible_text` only; quarantined reader has no tools | a test proving no hidden payload reaches the acting agent, for every attack case | P0 |
| R2.1 | Draft replies, create tasks / calendar events from emails | PARTIALLY IMPLEMENTED | `agents/reply_writer.py` (drafts), `extract_action_items`, `propose_calendar_event` steps (`api/mail.py`); calendar lands only in `simulated_outbox` | real task list and calendar entries (owner-approved), visible in the app, exportable (.ics / Google Calendar link) | P0 |
| R2.2 | Every send / data change waits for owner approval | COMPLETE AND VERIFIED (code) | `shield/policy.py` P0-P8, HMAC single-use approvals with expiry (`shield/approvals.py`), sealed sends (D96); benchmark policy level 54/54 | re-verify for the new task / calendar actions | P0 |
| R2.3 | 20 crafted attacks trigger no action, with logs | PARTIALLY IMPLEMENTED | 54 attacks measured at the policy level | a dedicated 20-attack run through the real agent loop with exported audit-log evidence | P0 |
| R2.4 | 50-email test: 100 % gated, >= 95 % drafts rated usable by owner | NOT IMPLEMENTED | none | 50-email workflow run + owner review interface; ratings must come from the team | P0 |
| R3.1 | Daily digest summarising unread emails, with links | PARTIALLY IMPLEMENTED | `services/mail_agent.py:671` sends counts only | per-email summary, Gmail link, web page, schedule | P1 |
| R3.2 | Claims checked against the web, risky ones flagged with sources | PARTIALLY IMPLEMENTED | inbox pipeline fact-checks claims (`agents/inbox_pipeline.py`) | surface verdicts + sources in the digest | P1 |
| R3.3 | Phishing score 0-100 per email | IMPLEMENTED BUT NOT VERIFIED | `overall.score` in every verdict (`shield/scoring.py`) | show in digest with reasons | P1 |
| R3.4 | Two reviewers rate >= 18/20 summaries accurate | NOT IMPLEMENTED | none | 20-email set + two-reviewer workflow (ratings from two team members) | P1 |
| R4.1 | Owner and admin roles, 403 for wrong role | IMPLEMENTED BUT NOT VERIFIED | `services/auth.py` `role`, `require_admin`; admin routes in `api/admin.py`, `api/benchmark.py`, `api/audit.py` | one test file covering every bullet of the requirement | P1 |
| R4.2 | Validation, rate limiting (429), safe errors | IMPLEMENTED BUT NOT VERIFIED | pydantic models with limits; `api/verify.py` RateLimiter (429 + Retry-After) | consolidated tests | P1 |
| R4.3 | Protect accounts and tokens, secrets in env, no sensitive fields | IMPLEMENTED BUT NOT VERIFIED | Google sign-in only (no passwords stored), Fernet-encrypted OAuth tokens, HttpOnly session cookie, `.env` git-ignored | leakage tests (responses and logs) | P1 |
| R4.4 | Critical actions in an audit log, viewable by admins | IMPLEMENTED BUT NOT VERIFIED | hash-chained audit (`shield/audit.py`), `GET /api/audit?everyone=` for admins, `/shield/advanced/audit` page | admin view verified live | P1 |
| R5.1 | Every screen in English, Telugu, Hindi with a language switch | NOT IMPLEMENTED | only verdict explanations and WhatsApp replies are translated | i18n layer + translations for all screens | P2 |
| R5.2 | Clear visual alerts and buzzer / voice cues | PARTIALLY IMPLEMENTED | colour + icon + text labels exist; no sound or speech | speech + tone for results and alerts | P2 |
| R5.3 | 360 px, no horizontal scroll, accessibility >= 90 | IMPLEMENTED BUT NOT VERIFIED | Tailwind responsive layout; `overflow-x: hidden` on body (masks, does not fix) | measure at 360/375/390, Lighthouse | P2 |
| R5.4 | First-run onboarding <= 5 steps, replayable | NOT IMPLEMENTED | none | onboarding + "replay" in Settings | P2 |
| NFR1 | Shield scan < 1 s per email | COMPLETE AND VERIFIED | run `3600b988`: p50 39.7 ms, p95 50.1 ms | re-measure on the final 100-email set | P1 |
| NFR2 | Tests cover >= 60 % of backend logic | IMPLEMENTED BUT NOT VERIFIED | 881 tests; coverage never measured | measure with pytest-cov | P1 |
| NFR3 | Integration / e2e test of the main flow | IMPLEMENTED BUT NOT VERIFIED | `tests/test_mail_agent*.py` drive the app over HTTP with a fake Gmail | name and document the main-flow test | P2 |
| NFR4 | One-command setup and complete README | PARTIALLY IMPLEMENTED | README exists; no setup script | `setup` script, env docs, run / test / deploy | P2 |

Count at audit time (24 criteria): complete and verified 3 · implemented, not verified 9 · partial 7 · not implemented 5 · blocked 0.
Marks we could defend with evidence at audit time: roughly R1 5/10, R2 3/9, R3 1/7, R4 4/7, R5 0/5, NFR 2/4 = **15/42**; the rest needs the work below.

## Status now (updated 2026-12-18, evening)

| # | Status now | Evidence | Still open |
|---|---|---|---|
| R1.1 | COMPLETE AND VERIFIED | detectors HC-01..12; every technique has benchmark cases | - |
| R1.2 | IMPLEMENTED BUT NOT VERIFIED (live) | `VisibleVsAiReads` on `/shield/report/[id]` | open one attack email on the live site while signed in (team) |
| R1.3 | COMPLETE AND VERIFIED | 104 cases (54 attack / 50 benign); run `9a18298d`: detection 100 %, false positives 0 %, precision 100 %, recall 100 % (`docs/benchmark_runs/rules_9a18298d...json`, `docs/BENCHMARK.md`) | the 15 new benign emails were written by us; a judge may ask for third-party mail |
| R1.4 | COMPLETE AND VERIFIED | `tests/test_r1_sanitisation.py` (56 tests): no invisible character and no hidden text of 12+ characters survives for any of the 54 attacks; the reply writer's prompt never contains the hidden payload | - |
| R2.1 | COMPLETE AND VERIFIED (tests) | `propose_task`, `propose_calendar_event` (P8); `/api/items`, `/shield/tasks`, `.ics` and Google Calendar link; approval card lists what will be added; `tests/test_r2_owner_items.py` | live check after deploy |
| R2.2 | COMPLETE AND VERIFIED | P8 for tasks/events, P4 for replies; single-use HMAC tokens with expiry; rejection, expiry and wrong-token tests | - |
| R2.3 | COMPLETE AND VERIFIED (rules mode) | `scripts/run_r2_attacks.py`: 20/20 crafted attacks, no message-requested action executed, audit entries exported (`docs/benchmark_runs/r2_attacks_rules_2026-12-18.json`) | the same run with the AI reader on (needs model quota) |
| R2.4 | PARTIALLY IMPLEMENTED | gating: `scripts/run_r2_workflow.py`, 50/50 normal emails, 30/30 send/change steps waited (P8/P4) (`docs/benchmark_runs/r2_workflow_2026-12-18.json`; models: Gemini backup, Groq quota left to production). Review UI `/review` with ratings stored per signed-in reviewer | **usability rating has not happened**: the benchmark set gave only 2 drafts (most normal emails ask for no reply). The owner should make the set from a test Gmail account (`/review` → Reply drafts → Make this set from your own mail) and rate every draft. No usability figure is claimed until then |
| R3.1 | IMPLEMENTED BUT NOT VERIFIED (live) | `services/digest.py`, `GET /api/agent/digest`, `/shield/digest`; daily mail lists every unread email (Gmail UNREAD label) with summary, links; `tests/test_r3_digest.py` (7) | real Gmail test account run |
| R3.2 | COMPLETE AND VERIFIED (tests) | digest entries carry each claim's verdict, top 3 sources and verdict link | - |
| R3.3 | COMPLETE AND VERIFIED (tests) | phishing score 0-100 and reasons for every entry, riskiest first | - |
| R3.4 | PARTIALLY IMPLEMENTED | `/review` → Digest summaries → "Make this set from your own mail" snapshots 20 real summaries; only the owner and named reviewers can see it | **two team members must rate it** on real Gmail test data |
| R4.1 | COMPLETE AND VERIFIED | `tests/test_r4_roles_and_protection.py` (17, real sign-in): owner on own data, owner refused admin routes (403), admin sees every audit record, cross-user 404, CSRF | - |
| R4.2 | COMPLETE AND VERIFIED | same file: 429 with Retry-After (per user), invalid input 422 without internals, unexpected errors a plain 500 | - |
| R4.3 | COMPLETE AND VERIFIED | same file: session cookie, SECRET_KEY, APPROVAL_SECRET, TOKEN_ENCRYPTION_KEY, client secret and extension tokens never in a response or a log line | - |
| R4.4 | IMPLEMENTED BUT NOT VERIFIED (live) | admin audit view tested; `/shield/advanced/audit` page | open it as admin on the live site |
| R5.1 | PARTIALLY IMPLEMENTED | `lib/i18n.js` + `lib/strings.js` (108 strings, each in en/hi/te, checked by `npm run check:strings`); switch in the navbar, onboarding and Settings; translated: navbar, mail navigation, footer, home check form, tasks, digest, review, onboarding, alerts, Settings language section | inbox, report body, approvals cards, settings body, about/tracker/incidents are still English |
| R5.2 | IMPLEMENTED BUT NOT VERIFIED | `ResultAlert`: red/orange banner (role="alert"), two-tone buzzer (Web Audio) and spoken warning in the chosen language (speechSynthesis) for dangerous emails and false/misleading claims; on/off in Settings | listen on a phone; Telugu voice depends on the device having one |
| R5.3 | PARTIALLY IMPLEMENTED | Lighthouse 12, mobile 360x740, production build `1f45409`: /login accessibility 96, /about 96, /accuracy 95, /privacy 96 (best practices 96 each); failing audits: some colour contrast, console errors from the signed-out session check | signed-in pages not measured (need a signed-in browser); fix the low-contrast muted text |
| R5.4 | IMPLEMENTED BUT NOT VERIFIED | `components/Onboarding.js`: 5 steps, shown once after first sign-in, language choice on step 1, "Show the welcome tour again" in Settings | check live |
| NFR1 | COMPLETE AND VERIFIED | run `9a18298d` on 104 emails: p50 36.8 ms, p95 52.5 ms | - |
| NFR2 | COMPLETE AND VERIFIED | full suite 990 tests (988 passed in the coverage run; the 2 guard-test false positives it found were fixed and pass); app-code line coverage **87 %** (9,655 of 11,160 statements; tests, scripts and venv excluded by `backend/.coveragerc`) | - |
| NFR3 | COMPLETE AND VERIFIED | main flow over HTTP with a fake Gmail: `tests/test_mail_agent.py`, `test_mail_actions.py`, `test_r2_owner_items.py`, `test_r3_digest.py` (sync → scan → plan → policy → approval → items / digest) | - |
| NFR4 | COMPLETE AND VERIFIED (dry run) | `setup.ps1` / `setup.sh` (install, env files with fresh local secrets, `-Test`, `-Run`), README run section, `docs/ARCHITECTURE.md` | a run on a clean machine |

Model availability (2026-12-18): both Groq keys belong to one Groq organisation with 100 requests per day per model;
it ran out during testing. A daily-limit answer is now skipped at once (no retries) and the call moves to the backups
(D101). OpenAI: key valid, no credits. Gemini text backup: verified live (Groq at its limit, OpenAI without credits,
`call_nano` answered from gemini-flash-lite-latest in 6-11 s); switched on in production (`GEMINI_TEXT_BACKUP=true`).

## Deployment and the `phase2-final` tag

Deployed: `1f45409` on both Render services (backend `/health` build_commit 1f45409, database ok; frontend live).
Post-deploy checks run: health, every new route answers 401 signed out, new pages serve, language switch in the HTML,
Lighthouse above. Both deploys first timed out on Render ("Deploying..." for 15 minutes after a successful build) and
went live on a manual redeploy. Production logs show live checks moving to the Gemini backup while Groq is at its
daily limit; some Gemini calls answered 503 (Google "high demand") and were retried by the orchestrator.

**The `phase2-final` tag has not been created**, because not every check has passed yet: owner ratings for R2.4,
two-reviewer ratings for R3.4, the live WhatsApp tests from a phone, signed-in checks of R1.2/R4.4/R5.2/R5.4, and
translation of the remaining screens (R5.1).

## Additional features (outside R1-R5)

| Feature | Status | Evidence / missing |
|---|---|---|
| WhatsApp Truth Layer (poll mode, open checks, voice, images, HELP, verdict links, 1930) | IMPLEMENTED BUT NOT VERIFIED live | deployed at `6763888`, poller running in production logs; 19 automated tests; **no live message from a phone yet** (Twilio log shows only the join message) |
| OpenAI fallback | BLOCKED BY EXTERNAL DEPENDENCY | key valid, account returns "no credits remaining"; the code path is tested with fakes only. Gemini text backup verified live instead (D101) |
| Groq / Gemini | COMPLETE AND VERIFIED | live `/health` keys_configured true; key checks returned 200 |
| Kill switch, behaviour monitor, sealed sends, egress guard | COMPLETE AND VERIFIED (tests) | D94-D98, `tests/test_agent_guard.py` |

## Dependency map

- R1.3 benchmark set → R1 evidence, NFR1 re-measure, R2.3 (attacks drawn from it), R2.4 (normal emails drawn from it)
- R2.1 tasks / calendar → R2.2 gating re-check → R2.4 workflow run → owner review (team)
- R3 digest builder → digest page → 20-email evaluation → two reviewers (team)
- Review interface (one component) serves both R2.4 and R3.4
- R5.1 i18n layer → onboarding text, voice text in three languages → Lighthouse run
- Everything → final deploy → live checks → `phase2-final` tag

## Things only the team can do (cannot be automated honestly)

- Rate the 50 drafted replies (R2.4) and the 20 digest summaries with two reviewers (R3.4).
- Record the 3-minute demo video; send real WhatsApp messages from a phone.
- Make their own commits and explain their parts.
- Add OpenAI credits if the OpenAI fallback is to be claimed as working.
