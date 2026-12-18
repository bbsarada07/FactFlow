# Decisions

Choices made where the build prompt was ambiguous, conflicted with the repo, or needed a judgement
call. Newest phase last. "Approved" means the team agreed to it explicitly.

## Phase 0 (approved 2026-10-22)

| # | Decision | Why |
|---|---|---|
| D1 | The prompt's `backend/app/` is `backend/`. Shield lives in `backend/shield/`, routers in `backend/api/`. | The existing backend is flat; one import style. |
| D2 | Verdict schemas live in `shield/schemas.py`, not `models/verdict.py`. | `backend/models/` holds the LLM clients; keeping schemas inside `shield/` keeps the package self-contained for the edge device. |
| D3 | New tables are SQLAlchemy models created by the existing `create_all` and add-missing-columns step, not SQL migration files. | The repo has no Alembic, and hand-written SQL would need one version per dialect and would bypass the SQLite fallback. |
| D4 | Rate limiting reuses the existing `RateLimiter` (`api/verify.py`) instead of adding slowapi. | Fewer dependencies; same behaviour. |
| D5 | Scoring is its own module (`shield/scoring.py`). | Policy and scoring tested separately. |
| D6 | `OPERATOR_TOKEN` protects approval decisions, policy-mode changes, Gmail connect and disconnect, and audit verify. The user enters it at runtime; the frontend keeps it in `sessionStorage` only (never in the bundle or in a `NEXT_PUBLIC_*` variable). The backend compares it in constant time and rate-limits failed attempts. Claim-check routes stay public but rate-limited. | The backend has no authentication; an HMAC-bound approval token stops tampering but not an outsider approving. Wired in when the routes are built (Phases 2-3). |
| D7 | Policy rules keep the prompt's names `P1`-`P8`. Checks ported from Sentinel are named by function: `E-EGRESS` (outgoing URLs), `E-FINANCIAL` (bank/card/identity numbers in outgoing text), `P0` (fail closed). Sentinel's recipient check is folded into `P4`. Strict-mode escalation is `S1`. | Sentinel's own `P-01`..`P-08` mean different things. |
| D8 | Extension: content scripts only on `mail.google.com`, `web.whatsapp.com`, `x.com`, `twitter.com`, `instagram.com`; other pages get the script injected on demand (`activeTab` + `chrome.scripting`), so right-click verify keeps working without `<all_urls>`. | Applies in the extension phase; right-click verify is re-tested then. |
| D9 | The "BEST APPS TRACK" navbar badge, a leftover from the earlier hackathon, is removed. Nothing else in the existing UI changes. | Team decision. |

## Plan additions (approved 2026-10-22)

| # | Addition |
|---|---|
| A1 | The Shield-OFF demo assistant uses a real LLM only. If the LLM is unavailable it says so and nothing is executed; there is no canned "attack succeeded" fallback (Sentinel's `NaiveAgent` had one; it is not ported). |
| A2 | Phase 4 measures how often each attack actually succeeds against the Shield-OFF assistant over about 20 runs per attack, and reports the rates as measured, including attacks that rarely or never succeed. |
| A3 | The benchmark's default mode is rules-only (`shield/scan.py`, no LLM, no quota use). The LLM mode is opt-in and its results are labelled as such. |

## Phase 1: Shield core

### Intake and limits

| # | Decision | Why |
|---|---|---|
| D10 | Inputs over 5 MB or with more than 20 attachments are rejected (`EmailInputError`, mapped to HTTP 4xx later). A body over 200,000 characters is **truncated, not rejected**, and the truncation is recorded in `analysis_failures` (+15 to the score). | "Max 200k chars of body processed" reads as a processing cap; rejecting long newsletters would be worse for users. **Phase 2: also floors the label at SUSPICIOUS (D37).** |
| D11 | Raw source vs plain paste is decided by looking for a header block (at least two header lines, one of them a common header). | A pasted forward that starts with "Note: ..." must not be parsed as headers. |

### Hidden-content detection

| # | Decision | Why |
|---|---|---|
| D12 | CSS is resolved without a browser: presentational attributes, then `<style>` rules in document order (no specificity), then inline styles. `@media` and other @-rules are skipped. Background defaults to white; dark mode is not modelled. | Good enough for the hiding techniques seen in practice; a full CSS engine is out of scope. Listed as a known limit. **Phase 2: specificity and @media added (D38).** |
| D13 | HC-02 boxes: `height`, `max-height`, `width`, `max-width` or `line-height` of 1px or less count only together with `overflow:hidden`/`clip`. Font size 2px or less always counts. | `max-height:0` without overflow hiding still shows the text. |
| D14 | HC-04: `left`/`top`/`right`/`text-indent`/`margin-*` of -999px or less; `position:absolute|fixed` with `left`/`top` of 5000px or more; zero `clip` rects; `clip-path: inset(50%|100%)`, `circle(0)`; `transform: scale(0)`. | Covers the standard screen-reader and spam hiding tricks. |
| D15 | Severity of hidden text depends on what it says: critical if it matches an injection rule, medium if it is prose (40+ characters and 6+ words), low otherwise. | A hidden marketing preheader is common and harmless; hidden instructions are not. |
| D16 | HC-06 does not flag ZWJ/ZWNJ between Indic or Arabic-script letters, ZWJ inside emoji sequences, tag characters inside emoji subdivision flags (e.g. the England flag), or a byte-order mark at the very start. | These are legitimate uses (prompt section 10). |
| D17 | HC-08 carriers (alt, title, aria-label, data-*, meta, hidden inputs, noscript, template, title, style/script text) become findings only when instruction-like or prose. Their text always appears in the "what the AI reads" view and its diff. | The diff should show everything an AI would read that a person does not; findings should not fire on "Company logo". |
| D18 | HC-11: a mismatch that goes through a known email click-tracking domain (`brands.yml: link_trackers`) is medium instead of high. | Newsletters routinely do this. |
| D19 | HC-12 runs only when the message has a `multipart/alternative` part with at least 5 words in each version. | Very short parts give meaningless Jaccard scores. |

### Rules and domains

| # | Decision | Why |
|---|---|---|
| D20 | Rules are matched on normalised text (Unicode Tags decoded, NFKC, invisible characters removed, Cyrillic/Greek lookalikes mapped to Latin, casefolded). Injection rules are tried with line breaks kept and with them flattened; scam rules use the flattened text. In a pattern, `[^.\n]` ("same sentence") also lets through a dot that is not followed by whitespace. | Without this, a line break or the dot in `x.com` stopped a rule from matching. |
| D21 | Registrable domains use the short multi-part suffix list in `brands.yml`, not the full Public Suffix List. | No extra dependency; covers Indian and common suffixes. Rare suffixes are a known limit. |
| D22 | `brands.yml` legitimate domains come from general knowledge and are marked **HUMAN MUST VERIFY**. Domains under `.bank.in` are treated as regulated (only banks can register there). | A wrong allowlist entry is a security bug, so it must be checked by a person before the demo. |
| D23 | No link is fetched and no DNS lookup is made in Phase 1. `ENABLE_LINK_EXPANSION` and `ENABLE_DNS_CHECKS` (both default off) arrive in Phase 2 with the SSRF-guarded fetcher. | Outbound requests need the SSRF guard first (AUDIT risk 5). |
| D24 | Plain `http://` links are not flagged. | Not in the spec, and strict mode escalates on any flagged link: it would pause most newsletters. **Reversed in Phase 2 (D39).** |

### Scoring and policy

| # | Decision | Why |
|---|---|---|
| D25 | Each entry in `analysis_failures` adds 15 (so two failures add 30). | "Any entry adds 15" read per entry; failures can only raise the score. |
| D26 | Confidence is a documented formula (`policy.yml: scoring.confidence`): 0.6 base, +0.1 per corroborating component, 0.9 when the hidden-injection override applies, -0.15 per analysis failure, clamped to 0.2-0.95. | The schema needs a number; this one is explainable. |
| D27 | Strict mode is applied as an upgrade on top of balanced: a balanced ALLOW becomes REQUIRE_APPROVAL (`S1`) when any signal is present. Without explicit signals, any label other than SAFE counts. | Guarantees strict is never looser than balanced (tested). |
| D28 | `E-EGRESS` blocks in both modes, like Sentinel's P-04. | Links and images in outgoing text can leak data. |
| D29 | An unknown action is BLOCK (`P0`), not REQUIRE_APPROVAL (`P8`). | Nothing not explicitly modelled should reach a human as if it were legitimate. |
| D30 | Origin is recomputed: an action's target counts as the user's only if the user typed it (`UserContext.user_values`); anything else, including a target a model invented, is untrusted. | Ported from Sentinel; stops a planner from laundering an injected address. |
| D31 | Loosening the policy (strict to balanced, or adding a trusted domain) needs `confirm=True`; tightening does not. A change takes effect only after the audit callback succeeds. | Ported from Sentinel's monotonic policy store. |

### Approvals, audit, redaction

| # | Decision | Why |
|---|---|---|
| D32 | The audit hash covers `actor` and `event_type` as well as the payload: `SHA-256(prev_hash \| canonical_json({actor, event_type, payload}) \| ts \| seq)`. `ts` is stored as the exact string hashed; `seq` is the primary key. | Stricter than the spec (changing who did something is detected); the primary key stops two writers forking the chain. |
| D33 | The approval token is HMAC-SHA256 over the approval id, `email_id`, `action`, `target` and expiry. The secret must be at least 32 bytes or nothing is created. Decisions use a conditional update so a token works once even under concurrent requests. Refused decisions are audited. | Section 7. |
| D34 | Redaction placeholders are `[KIND]`. When a request needs to restore values, `Redactor(numbered=True)` gives `[KIND_n]` and keeps the map in that object only (never stored). `services/text_utils.redact_pii` is unchanged. | The registry's repeat matching depends on the old placeholders. |
| D35 | `shield/` imports nothing from FastAPI, SQLAlchemy, `config.py` or `database/` (tested). Storage is in `services/shield_store.py`. | Edge reuse later. |
| D36 | Before the LLM layer exists, "what the hidden text tried to do" (`attempted_actions`) is read deterministically from injection rule hits and the addresses/URLs in the text. Phase 2 merges the LLM's reading. | Lets the policy engine and the UI show blocked attempts from Phase 1. |

### Dependencies

`pyyaml==6.0.3` (configuration), `pypdf==6.21.2` (PDF attachment text and metadata, HC-09).

### Deferred from Phase 1

`APPROVAL_SECRET` and `OPERATOR_TOKEN` settings are added with the routes that use them (Phases 2-3).
The `emails`, `simulated_outbox` and `benchmark_runs` tables arrive with the features that write to them.

## Phase 2: LLM layer and inbox pipeline

### Team additions (2026-10-22)

| # | Decision |
|---|---|
| D37 | A truncated body, or an attachment that could not be fully read (PDF over 20 pages, unreadable PDF, text over 50,000 bytes), adds an `analysis_failures` entry (+15) and floors the label at SUSPICIOUS. Unscanned content is never treated as clean. A failed *model* call on a fully scanned message adds +15 but does not floor the label, since the rules saw everything; strict mode still pauses every step on it (rule S1). |
| D38 | `css.py` now applies `<style>` rules by specificity then source order, with `!important` and inline styles in the browser's order, and evaluates `@media` for an 800px desktop screen in light mode. Known misses, pinned by tests: content hidden only on phones (`max-width` queries), only in dark mode, or inside `@supports`. |
| D39 | Plain `http://` links are flagged `no_https` (low). With strict mode this pauses messages that use plain-http links. |
| D40 | Every outbound fetch of a URL FactFlow did not choose goes through `services/safe_fetch.py`: http/https only; every resolved address must be public; the connection goes to the checked address (TLS still verifies the host name via SNI); every redirect is re-checked; no proxies, no cookies, time and size caps. Used by the existing URL and image inputs and by link expansion. |
| D41 | `OPERATOR_TOKEN` and `APPROVAL_SECRET` are wired in (see D6 and `docs/API_CONTRACT.md`). Besides the routes listed in D6, the operator token also protects the inbox list and the audit list, because both expose other people's messages. Single analyses stay readable by their unguessable id, like `/api/result/{id}`. |

### Design choices

| # | Decision | Why |
|---|---|---|
| D42 | The quarantined reader makes one model call per message that does injection classification, a scam second opinion and claim extraction. Its JSON is validated by Pydantic; anything else is discarded and becomes an analysis failure. Unknown action names map to `execute_instruction_from_content`, so they are always blocked. | Keeps token use low (one call instead of three) without weakening the schema check. |
| D43 | Before the reader call, PII is redacted with numbered placeholders. Afterwards, addresses in quotes and attempted actions are restored for display; claims stay redacted, because they go on to more model calls. | Section 4.7: no PII to external models. |
| D44 | The agent extensions in section 5 for Intake (input type), Source Tracer (sender and link reputation) and Harm Assessor (fraud harm) are deterministic code, not extra model calls. Deep Reasoning is used only through the existing claim pipeline. | Token budget (MEASUREMENTS.md); these checks need no model. |
| D45 | The explainer sees FactFlow's findings plus short quoted strings (claims, addresses the message named) in an untrusted block, never the message itself. Links and addresses are removed from its output by code. | A steered model cannot plant a link in the WhatsApp warning. |
| D46 | Claims extracted from messages are fact-checked as **private** claims (never in the public registry). A repeated claim reuses any earlier verdict from the last 7 days, public or private, inside the inbox pipeline only. `autopsy_id` is the claim's request id (`/api/result/{id}`). A SATIRE verdict is reported as UNVERIFIED, because the brief's claim verdicts have no SATIRE. | Email content can be personal; reuse saves the most tokens. |
| D47 | Every inbox model call is capped at `INBOX_LLM_TIMEOUT_SECONDS` (25 s); after that the analysis continues rules-only with the failure recorded. | Measured: a rate-limited provider was retried for 80 s (MEASUREMENTS.md). |
| D48 | For DANGEROUS messages the pipeline proposes `report_phishing` and `quarantine_email` (origin `user`). In strict mode these too go to approval (S1), as the addendum asks ("every step"). Approved actions are not executed yet; the simulated outbox comes in Phase 4. | Brief, Addendum A1.4. |
| D49 | The verdict gains optional fields: `mode`, `pipeline_version`, `input_type`, `message`, `harm`, `llm_usage`, and `links.items[].expanded_to`. `latency_ms.per_stage` is in milliseconds with one decimal. | The UI needs them; sub-millisecond stages showed as 0. |
| D50 | Policy settings changed at runtime are kept in memory and in the audit log; a restart returns to `policy.yml`. A change is written to the audit log before it is applied, under a lock. | Simple; no extra table yet. |
| D51 | The email cache key is SHA-256 of the raw bytes + pipeline version + mode + explanation language. `force=true` bypasses it. | Section 13; the language changes the explanation. |
| D52 | The existing fact-check pipeline is hardened: every agent prompt marks forwards, pages, OCR text, search titles and snippets as `<untrusted_content>`; fetched pages are reduced to the text a reader sees; invisible characters are removed before any agent. Detected hidden text and AI-directed instructions become manipulation markers in the report, without quoting them. | Section 5. The regression tests use a deliberately gullible fake model. |
| D53 | QR codes are decoded with OpenCV 4.14 (`opencv-python-headless`), not the newer 5.0 major release. Image size is checked before decoding. A link found in a QR code is at least medium severity. | Boring, stable library (Rule 6); refuses decompression bombs; a link hidden in a picture is itself a signal. |

### Dependencies

`opencv-python-headless==4.14.0.94` (QR), `dnspython==2.9.0` (optional DNS checks),
`segno==1.6.6` (dev only: generates the QR image in the demo emails).

## Phase 3: mail provider, mail agent, policy modes

### Scope changes agreed by the team (2026-10-22)

| # | Decision |
|---|---|
| D54 | Phase 6 (Gmail banner in the extension) is cut; the extension is unchanged. Phase 7 is reduced to README, DEMO_SCRIPT and BENCHMARK. A teammate builds the frontend pages, so this phase delivers backend routes and `docs/API_CONTRACT.md` only. |
| D55 | In strict mode, `report_phishing` and `quarantine_email` (and the `summarize` warning summary) run automatically with an audit entry and a `notice` on the policy decision; they create no approval. Approvals remain for anything that sends data out or opens links, and, as Addendum A1.4 says, for the other agent steps when the message raised a signal. P1/P2 always apply. |

### Design choices

| # | Decision | Why |
|---|---|---|
| D56 | Gmail and Google OAuth are called with `httpx` directly instead of `google-api-python-client` and `google-auth-oauthlib` (Rule 11). | Async, like the rest of the pipeline; every request explicit (which makes the read-only guarantee testable); the recorded fixtures replay through one mock transport; two fewer heavy dependencies. |
| D57 | The test fixtures in `tests/fixtures/gmail/` are built from the documented Gmail API formats (`scripts/build_gmail_fixtures.py`). They are not captures from a live account; none existed yet. `docs/GMAIL_SETUP.md` lists what to verify against live Gmail. | Honest labelling of test data. |
| D58 | The only scope is `gmail.readonly`, without `include_granted_scopes`. A token granted with any extra scope is refused and revoked at once. A test scans all code for any other Google scope and for the full-access `https://mail.google.com/`. | Read-only by construction, not by convention. |
| D59 | The OAuth callback is public (Google's redirect cannot carry the operator header). It is protected by a single-use, 10-minute `state` created only by an operator-authenticated connect, by PKCE (S256), and by a rate limit. Pending states are kept in memory; a restart cancels unfinished connects. | Standard OAuth protection. |
| D60 | New mail is found with `messages.list` (`labelIds=INBOX`, `q=after:<epoch>`). The cursor is the last sync's start minus 2 minutes, and deduplication is by message id (a unique constraint), so the overlap is safe. The cursor does not move when messages were deferred (per-minute cap) or failed, so none are skipped. The first connect takes the 20 most recent messages; later syncs take at most 50. | Simpler and more robust than `historyId` for a prototype; behaviour is the same for the agent. |
| D61 | Tokens are Fernet-encrypted (`TOKEN_ENCRYPTION_KEY`). An expired or revoked refresh token sets the account to `reconnect_required` and wipes the stored tokens; the poller logs a warning and keeps running. Disconnect revokes at Google and deletes locally even if Google is unreachable. | A2.1. |
| D62 | The mail agent's rules (states, transitions, planner, effects) are pure code in `shield/mail_agent.py`; persistence and execution are in `services/mail_agent.py`. | Keeps `shield/` reusable and testable. |
| D63 | The planner uses only structured verdict fields: label, `reply_requested`, has-headers, attempted actions. On its own it plans only steps whose effect stays inside FactFlow: summary, action items, a stored draft, and the protective flags. Outgoing steps (forward, share, open link, calendar) are planned only when the user asks for them (`POST /api/mail/tasks/{id}/steps`), and they always meet the policy. Actions the message tried to trigger become blocked steps with `requested_by: "message"`. | Clean mail is "handled automatically" (A3.4) without the agent ever deciding on its own to send anything. |
| D64 | A forward to an allowlisted recipient still needs approval: P4 passes, then P8 applies (fail closed). | "Approvals remain for anything that sends data out." |
| D65 | Approvals are created only for agent steps. Analysing a message (`/api/inbox/analyze`) never creates approvals. Without `APPROVAL_SECRET`, steps that need approval are `blocked` with a notice (fail closed). | One source of approvals; no orphan approvals. |
| D66 | Execution commits the effect, the step's status and the task's steps together, then writes the audit entry. The outbox's unique `step_id` means a step reaches it at most once. The executor also refuses any step whose origin is the message, even if a policy bug allowed it. | Atomic and idempotent under retries. SQLite allows one writer at a time, which this order respects. |
| D67 | `GET /api/inbox/{id}` and its stream need the operator token or a view token. The view token is an HMAC of the email id under `SECRET_KEY`, never stored, and given only to whoever submitted the message. Messages from the mail agent have none. | "Protect everything that shows message content." |
| D68 | `llm_status` reports `ok`, `not_used`, `disabled`, `llm_unavailable` or `quota_exhausted`. A daily-quota 429 trips a breaker until the provider's retry time, so later messages go straight to rules-only without waiting. In strict mode the policy reason states why steps paused. A malformed reader answer counts as `llm_unavailable`. | Visible degradation, never silent. |
| D69 | The provider setting `auto` uses Gmail when connected and the demo inbox otherwise, but not when Gmail needs reconnecting: sync then answers 409 instead of quietly reading the demo inbox. | The user must see that Gmail needs attention. |
| D70 | The provider choice, the OAuth states and the policy settings are kept in memory; a restart resets them. **Partly superseded by D84** (policy mode and provider choice are now stored). | Prototype; audit entries keep the history. |
| D71 | Database tests run on SQLite by default and on PostgreSQL when `FACTFLOW_TEST_DATABASE_URL` points to a disposable database (tables are dropped before each test). A `factflow_test` database was created on the local PostgreSQL 16 for this. | Both supported back-ends tested. |

### Dependencies

`cryptography==50.0.2` (already installed through `google-auth`; now pinned directly) for Fernet.
No Google client libraries (D56).

## Phase 4 review (2026-10-23)

The review of commit `427136e` is logged in `docs/REVIEW_PHASE4_5.md`. Decisions taken there:

| # | Decision | Why |
|---|---|---|
| D72 | Every figure in `docs/BENCHMARK.md` is generated from a saved run output (`docs/benchmark_runs/`) and cites its run id. Anything without a run says "pending, not measured". | Fabricated attack-success figures were found and removed. |
| D73 | Benchmark expected labels are never changed to fit the output. False positives are diagnosed case by case; a case is fixed only when the test data itself is wrong (2026-11-21: seven "benign" brand emails on fake domains now use the real domains, and a test proves the fake-domain version is still flagged). Rules added after seeing a miss are disclosed next to the result. | Tuning to our own test set would inflate the numbers, so every change is shown. |

## Phase 5: WhatsApp checks

### Design choices

| # | Decision | Why |
|---|---|---|
| D74 | Twilio is the default provider (the WhatsApp sandbox needs no business verification). `shield/providers/whatsapp.py` has a provider interface with Twilio and Meta Cloud API classes. Meta signature checks and parsing work; Meta sending and media download are not implemented, so Meta replies are DRY RUN. | Spec 5A: Twilio sandbox by default, generic interface for Meta. |
| D75 | Twilio signatures follow Twilio's own validator: names sorted, a repeated name's values sorted and de-duplicated, and the URL tried as given, without its port and with the default port. The URL is `PUBLIC_BASE_URL` + path, because behind a tunnel the local URL differs. Constant-time compare, 403 before anything else is read. Tests use Twilio's published vectors. There is no bypass setting. | A webhook must never be processed unsigned. |
| D76 | The webhook answers at once with empty TwiML and checks the message in the background. The reply is a separate REST call to the sender of that message only. Without send credentials, the reply is written to the audit log as DRY RUN and nothing is sent. | Providers time out slow webhooks; delivery is never faked. |
| D77 | Privacy: only `sha256(WHATSAPP_HASH_SALT + ":" + number)` is stored (`whatsapp_checks`, `whatsapp_opt_outs`, audit actor `whatsapp:<first 12 hex>`). The analysis row (`emails`, `source=whatsapp`) keeps a verdict with the message text and every excerpt of it removed (`strip_message_text`). The app's log sink runs with `diagnose=False`, so tracebacks never print variables. | Spec 5C: number and message bodies never in logs or the database. |
| D78 | Exception to D77, flagged for the team: claims extracted from a WhatsApp message are fact-checked by the existing six-agent pipeline, which needs a `claims` row. These rows are PII-redacted, private (never in the public registry) and hold one claim sentence, not the message. | The spec asks for both a claim fact-check and no stored bodies; this is the narrowest way to do both. |
| D79 | Replies are built only from fixed templates (`shield/config/whatsapp_templates.yml`, en/hi/te) and FactFlow's own findings, never from model output or the message. "Limited check" marks any reply where the AI part did not run. Hindi and Telugu texts need native-speaker review. | A hostile message cannot write FactFlow's reply; the quota fallback is the normal path. |
| D80 | Helplines (`shield/config/helplines.yml`: 1930 and cybercrime.gov.in) are shown for scam-like results and are marked HUMAN MUST VERIFY until a person confirms them against the source and fills in `verified_by` / `verified_on`. | Spec 5B. |
| D81 | Abuse controls: STOP/START (also UNSUBSCRIBE/UNSTOP) are handled before the rate limit, so opting out always works. 10 checks per sender per sliding hour (the existing `RateLimiter`, now with a `window`); over the limit nothing is sent (no amplification). Text up to 4096 characters, media up to 5 MB (one item), webhook body up to 64 KB. A retried webhook (same message id) is answered once. | Spec 5C. |
| D82 | Images: the existing screenshot reader (Gemma when configured, otherwise Tesseract) plus the QR decoder. When Tesseract lacks `hin`/`tel` data and the image looks Hindi or Telugu, or no text was read, the reply says so. Voice notes get "not supported yet". | Spec 5B. |
| D83 | The report link is `FRONTEND_URL/inbox/<id>?view_token=...`, included only when `FRONTEND_URL` is https. The page itself is built by the frontend team. | No localhost links in messages to people. |

## Final build (2026-10-23)

| # | Decision | Why |
|---|---|---|
| D84 | The policy mode and the chosen mail provider are stored in a `runtime_settings` table (SQLite and PostgreSQL) and restored at startup, with a `settings_restored` audit entry. A missing or invalid stored mode starts in `strict`, and an invalid provider in `auto`. A change is audited, then saved, then applied in memory; if saving fails, the change is refused (503) and a `policy_change_not_saved` entry is written. Loosening still needs `confirm=true`. | Hosts restart services without warning. A restart must keep the operator's choice and must never loosen the policy. |
| D85 | Still kept in memory: pending Gmail OAuth connections (single-use, 10 minutes; a restart cancels an unfinished connect), rate limiters, the benchmark run lock and the trusted-domain list (a restart empties it, which is tighter). | Short-lived state; losing it is safe. |

## RAG v1: Semantic Knowledge Retrieval (2026-11-04)

### Design choices

| # | Decision | Why |
|---|---|---|
| D86 | Local embedding engine: `sentence-transformers` with `all-MiniLM-L6-v2` (384-dimensional dense vectors, CPU execution, local cached weights). Zero network calls and zero LLM calls anywhere in the retrieval path. | Compact (~90 MB model, 384 dims), fast on CPU (<15 ms per encode), runs completely offline without API keys or quota, producing well-calibrated semantic representations. |
| D87 | Similarity threshold: configured at conservative 0.60 cosine similarity (calibrated with `all-MiniLM-L6-v2` normalized embeddings). Matches below threshold yield an empty retrieval result with "no matching verified record". | Empirical measurements show strong separation: near-verbatim queries score 0.76 - 0.97, related semantic queries score 0.64 - 0.74, near-miss adversarial keyword distractors score 0.18 - 0.34, and benign/unrelated queries score < 0.15. Setting the threshold at 0.60 provides a clean 0.26 margin above adversarial near-misses while reliably retrieving relevant scheme and scam templates without hallucinated or weak internal citations. |
| D88 | Storage: new `kb_documents` table in existing SQLite and PostgreSQL database via SQLAlchemy model. Vector embeddings stored as JSON array of 384 floats. Cosine similarity performed in-memory via NumPy `np.dot`. | Zero new infrastructure (no pgvector, no Docker, no external vector DB service). Given a corpus size of a few hundred to thousand short documents, NumPy vectorized dot product runs in <5 ms, easily beating the p95 < 200 ms latency requirement. |
| D89 | Integration boundaries: RAG retrieval acts as a secondary, additive signal. In Source Tracer, internal hits are labelled `origin: "internal"` (distinct from web sources) and subject to standard credibility and grounding. In Shield, scam template retrieval provides additive evidence (`scam_template_hit`) without altering rule hits or severity thresholds. The existing RapidFuzz repeat-claim registry is left completely untouched. | Maintains backwards compatibility, prevents regressions in existing detectors, and ensures every internal citation is grounded and transparent. |
| D90 | Evidence on a cloud host (2026-11-22): every live check on Render came back UNVERIFIED. DuckDuckGo times out and GDELT rate-limits Render's shared IP addresses, so only Google Fact Check and NewsAPI (30-day window) answered; and IFCN-certified fact-checkers (Vishvas News, Fact Crescendo, NewsMeter, The Logical Indian, Youturn, India Today Fact Check) were tier 3, so a rumour refuted by six of them counted one strong source. Fix: two keyless news providers that answer cloud hosts (Bing News RSS, whose links carry the article address; Google News RSS, tiered by the publisher address the feed names), the certified fact-checkers and major national newsrooms added to tier 2, and a rate-limited fast-model call moves to the large model (separate Groq per-minute budget) instead of waiting. The gate itself is unchanged: two tier 1-2 sources and 0.6 confidence are still required, and an unreported claim still returns UNVERIFIED. | A simulated Render run (DuckDuckGo and GDELT failing, KB off) went from 3/3 UNVERIFIED to UNESCO anthem FALSE, Chandrayaan-3 landing TRUE, new Rs 1000 note FALSE, 2024 T20 World Cup TRUE, and a made-up local claim still UNVERIFIED. |
| D91 | One evidence rule for every verdict (2026-12-06, `agents/evidence_rules.py`), used by the gate, the evidence gaps and the result. A definite verdict needs MIN_STRONG_SOURCES (2) independent tier 1-2 sources that are relevant (>= 0.6) and agree with it (SUPPORTS for TRUE, REFUTES for FALSE), or one official primary source (PRIMARY_DOMAINS: the body that issued the rule, statement or data) that directly establishes it (relevance >= 0.8). Independence: one publisher counts once (subdomains included) and outlets carrying the same wire story or press release (near-verbatim headlines, rapidfuzz ratio >= 90 after removing agency tags) count once; independent reports of the same event in their own words count separately. Equally strong credible disagreement gives no verdict. Fact-checks are evidence like any other source, never required; at most 5 of the 12 candidates (fewer tokens per check on the free tier), and their absence is noted only when the claim stays unverified. | The old rule counted any kept tier 1-2 item, so two neutral background articles could carry a FALSE, one article syndicated five times counted five times, and an RBI or PIB statement that settles a claim could never be enough alone. |
| D92 | Search answers are recorded as ok / no_results / failed / skipped with their time, and a check whose every external search failed says so first ("the evidence search could not run") instead of looking like "nothing was found" (`claims.search_status`: complete / partial / failed). Answers are cached for SEARCH_CACHE_HOURS (6 h); claim extraction and the evidence judgement run at temperature 0, and the judgement uses the larger model (fallback to the fast one when rate limited). DuckDuckGo: the `ddgs` library's own DuckDuckGo backend now returns "no results" to automated requests even from a laptop, and "auto" walks other engines one by one, which cloud IPs refuse; the step is web-only with a 12 s deadline and pauses for 10 minutes after a failure. | The same claim gave different verdicts early and late in a session: Google News and Bing rate-limit repeated queries, failed providers were paused for some checks and not others, the fast model was swapped for the large one when rate limited, and both ran at temperature 0.2. |
| D93 | The mail agent is stricter (2026-12-06): a new account starts on "drafts" (nothing is sent until approved or until its owner chooses automatic); an automatic reply needs DKIM and DMARC to pass, like a file already did; a trusted domain no longer stands in for a contact you have written to; at most AUTO_SEND_MAX_PER_DAY (20) automatic messages per 24 h. | A forged From can copy a contact's address; sending on someone's behalf should be opt-in; a loop or bug must not send without limit. |
| D94 | Stop conditions (2026-12-08, `services/agent_guard.py`): a global kill switch (admins via `PUT /api/admin/agents`, or `AGENTS_PAUSED=true` on the server), a user's "Stop everything" (cancels every queued message, autonomy off, paused) and Resume. While paused an agent still reads, checks and quarantines but sends nothing on its own, and the dispatcher holds automatic messages already queued; mail a person approved or wrote is not held. Resuming gives held messages a fresh undo window. | Agents must have explicit, reliable shutdown that their own output cannot reach; protective steps keep running so a pause never leaves an inbox unguarded. |
| D95 | Behaviour monitor: after every automatic send the agent's recent activity is checked, and it pauses itself (with an alert and an audit entry) on more than MONITOR_MAX_SENDS_10MIN automatic sends in 10 minutes, MONITOR_MAX_FILES_HOUR files or MONITOR_MAX_RECIPIENTS_HOUR different addresses in an hour, or MONITOR_MAX_DANGEROUS_HOUR dangerous emails arriving in an hour. Every change that gives the agent more power (looser rules, new trusted domains, automatic sending, Gmail act access, a new extension token) raises a security alert to the owner. | Agents can do legitimate-looking actions in unusual combinations that per-action rules allow; a change the owner did not make is how a hijacked account shows itself. |
| D96 | Sealed hand-offs: every outgoing message carries an HMAC (APPROVAL_SECRET) over its id, owner, origin, recipient, subject, body hash, files, task, step and thread. The dispatcher refuses a message whose seal does not match ("changed after it was decided") and alerts the owner; with no secret nothing is sent. | The planner, the approval and the sender are separate steps; a message altered between them (by a bug, a compromised store or a delegated step) must never leave. |
| D97 | Least privilege for Gmail: connecting asks only for `gmail.readonly`; label, archive and send (`gmail.modify` + `gmail.send`) are a separate, explicit "Let FactFlow act on my mail". A read-only agent checks every email and alerts inside FactFlow but changes nothing in Gmail. | `gmail.modify` already includes sending, so the meaningful split is read versus act; most protection needs only read. |
| D98 | Default-deny egress (`services/egress.py`): every httpx client the backend creates gets a transport that refuses any host not on EGRESS_ALLOWED_HOSTS (models, Google sign-in and Gmail, the evidence sources, Twilio/Meta) plus the app's own URLs; `EGRESS_MODE` enforce/log/off. The only exception is the link checker (`services/safe_fetch.py`), which has its own public-address guard. DuckDuckGo (its own HTTP stack, outside the guard) is off by default. PDF attachments are parsed in a separate isolated Python process (`-I`), killed after PDF_PARSE_TIMEOUT_SECONDS and on Linux limited to 512 MB and a few CPU seconds. | Network limits must be enforced outside anything an agent can influence; a crafted PDF must only be able to hurt a throw-away process. |
| D99 | WhatsApp go-live (2026-12-18): Twilio's new trial console has no place to set the sandbox webhook, and its API refuses sender configuration on trial accounts, but it does let the account read its message list and send replies. So `WHATSAPP_INBOUND=poll` reads new inbound messages every 4 s and feeds them to the same handler as the webhook (one way in at a time, each message id answered once). Unlinked numbers may check when `WHATSAPP_REQUIRE_LINK=false`; replies are fact-checks (verdict, fixed reason, publishers, a shared verdict link to forward) with scam warnings kept; voice notes are transcribed with Groq Whisper; HELP/hi get a menu. | The demo has to work from a phone today on a free account; a judge's first message should get an answer, not "link your account first". The quoted claim is the one piece of message text in a reply: clipped, links and numbers removed. |
| D100 | OpenAI as the backup model provider (2026-12-18, sponsor): a Groq call that fails for good (rate limit, daily quota, outage) is retried once on `OPENAI_MODEL` (default gpt-5.4-mini); `OPENAI_JUDGE=true` makes OpenAI the first choice for the evidence judgement with Groq behind it. An account without credits switches the backup off for 10 minutes at a time. api.openai.com is on the egress allow-list. | Groq's free daily token quota is the single point of failure seen in testing; a paid-credit backup keeps checks answering without changing the default path. |
| D101 | Groq's daily quota (2026-12-18): both free Groq keys reached 100 requests/day per model during testing. A Groq 429 that names a per-day limit (RPD/TPD) is no longer retried: the model is skipped until the wait Groq gives (at most 3 h; 30 min if none), so a call moves to the other Groq model and then the backups at once instead of waiting about a minute. A second backup, Gemini (`GEMINI_TEXT_MODEL`, default gemini-flash-lite-latest, through Gemini's OpenAI-compatible endpoint with GEMINI_API_KEY), runs after OpenAI when `GEMINI_TEXT_BACKUP=true`. This lets Gemini write a verdict when Groq cannot, which the provider routing in config.py had reserved for Groq, so it is off by default and turned on only in production. The evidence rule (D91) is unchanged: the backup model judges the same evidence under the same gate. | Verified live on 2026-12-18: with both Groq models at their daily limit and the OpenAI key without credits, `call_nano` answered from Gemini in 6-11 s. A daily limit is not a transient error; waiting it out turned every check into a time-out. |
| D102 | Daily digest and review sets (R3, R2.4; 2026-12-18): the digest is built from verdicts already stored (summary from the quarantined reader, phishing score and reasons, claims with their fact-check verdict and top sources), so building it costs no model call; unread status is asked from Gmail (`INBOX` + `UNREAD`) at digest time rather than stored. The mailed digest removes every link and address that came from an email: a digest that repeats a phishing link in a trusted-looking FactFlow message would help the attacker. Evaluation sets are rated by signed-in accounts only (one rating per reviewer and item); the R3 set is snapshotted from the owner's own digest and is visible only to the owner, the reviewers they name and admins. No rating is generated. | The brief asks for summaries rated by two reviewers on real Gmail test data and for drafts rated by the owner; a number that does not come from real people's ratings would be fabricated. |
