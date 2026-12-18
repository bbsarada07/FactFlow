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

## Additional features (outside R1-R5)

| Feature | Status | Evidence / missing |
|---|---|---|
| WhatsApp Truth Layer (poll mode, open checks, voice, images, HELP, verdict links, 1930) | IMPLEMENTED BUT NOT VERIFIED live | deployed at `6763888`, poller running in production logs; 19 automated tests; **no live message from a phone yet** (Twilio log shows only the join message) |
| OpenAI fallback | BLOCKED BY EXTERNAL DEPENDENCY | key valid, account returns "no credits remaining"; the code path is tested with fakes only |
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
