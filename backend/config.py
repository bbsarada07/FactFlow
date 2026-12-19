"""Central configuration, loaded from backend/.env."""
from functools import lru_cache
from typing import Literal
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Inference (any OpenAI-compatible provider; Groq by default)
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1/"
    NANO_MODEL: str = "openai/gpt-oss-20b"
    ULTRA_MODEL: str = "openai/gpt-oss-120b"
    VISION_MODEL: str = "qwen/qwen3.8-27b"
    # Provider routing. Every verdict, reason, correction and harm score comes from the reasoning
    # provider, which can only be Groq (its backups, OpenAI and the opt-in Gemini text backup, run only when Groq
    # fails; D100, D101). Gemma 4 (Gemini API) only reads screenshots: it returns
    # the visible text and a few visible cues, never a verdict. VISION_PROVIDER "gemini" falls
    # back to Tesseract when the key is missing or Gemma fails; "none" means Tesseract only.
    REASONING_PROVIDER: Literal["groq"] = "groq"
    VISION_PROVIDER: Literal["gemini", "groq", "none"] = "gemini"
    GEMINI_API_KEY: str = ""
    # OpenAI as the backup model provider: a Groq call that fails for good (rate limit, quota, outage) is retried
    # on OPENAI_MODEL. OPENAI_JUDGE=true also makes it the first choice for the evidence judgement (Groq then backs
    # it up). Empty OPENAI_API_KEY = off. An account without credits switches the backup off for 10 minutes at a time.
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-5.4-mini"
    OPENAI_REASONING_EFFORT: str = "low"  # sent only to reasoning models (gpt-5*, o*); empty = model default
    OPENAI_JUDGE: bool = False
    # Second backup, after OpenAI: Gemini through its OpenAI-compatible endpoint, with GEMINI_API_KEY. Off by default
    # because it lets Gemini write verdicts when Groq cannot (D101); turn it on when Groq's daily quota runs out.
    GEMINI_TEXT_BACKUP: bool = False
    GEMINI_TEXT_MODEL: str = "gemini-flash-lite-latest"
    GEMINI_OPENAI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    GEMMA_MODEL: str = "gemma-4-26b-a4b-it"  # listed by the Gemini API models endpoint, 2026-10-21
    GEMMA_MAX_IMAGE_BYTES: int = 5 * 1024 * 1024
    # Sent only to models that accept it (gpt-oss family); blank disables.
    NANO_REASONING_EFFORT: str = "low"
    ULTRA_REASONING_EFFORT: str = "medium"
    LLM_TIMEOUT_SECONDS: float = 60.0

    # Evidence sources
    NEWS_API_KEY: str = ""
    GOOGLE_FACT_CHECK_API_KEY: str = ""
    TESSERACT_CMD: str = ""
    GDELT_ENABLED: bool = True
    GDELT_URL: str = "https://api.gdeltproject.org/api/v2/doc/doc"
    GDELT_ARCHIVE_START: str = "2017-01-01"  # earliest date the DOC API accepts (verified 2026-10-21)
    # Search window for date-capable news sources (GDELT). Claims about events older than
    # this are searched without a date filter. NewsAPI keeps its free-plan window (~30 days).
    NEWS_WINDOW_DAYS: int = 90

    # Source credibility tiers: fixed allow-lists (comma-separated domains), never model-assigned.
    # Suffix entries starting with "." match any domain ending in them.
    TIER_1_DOMAINS: str = (
        "aninews.in,pib.gov.in,ptinews.com,reuters.com,apnews.com,who.int,rbi.org.in,npci.org.in,.gov.in,.nic.in,"
        "olympics.com,icc-cricket.com"
    )
    # Official primary sources: the bodies that issue the rules, statements and data claims are about. One of these
    # that directly establishes a claim is enough for a verdict (agents/evidence_rules.py); wire services and
    # newsrooms are not on this list, because they report what these bodies said.
    PRIMARY_DOMAINS: str = "pib.gov.in,rbi.org.in,npci.org.in,who.int,.gov.in,.nic.in,olympics.com,icc-cricket.com"
    # Tier 2 = established national newsrooms and IFCN-certified fact-checkers (Vishvas News, Fact Crescendo,
    # NewsMeter, The Logical Indian, Youturn and India Today's fact-check desk are IFCN signatories like Alt News,
    # BOOM and Factly). Without them a rumour refuted by six certified fact-checkers counted one strong source.
    TIER_2_DOMAINS: str = (
        "siasat.com,telanganatoday.com,thehindu.com,timesofindia.indiatimes.com,indianexpress.com,"
        "ndtv.com,news18.com,altnews.in,boomlive.in,factly.in,"
        "afp.com,newschecker.in,thequint.com,snopes.com,"
        "vishvasnews.com,factcrescendo.com,newsmeter.in,thelogicalindian.com,youturn.in,indiatoday.in,"
        "hindustantimes.com,livemint.com,economictimes.indiatimes.com,business-standard.com,thehindubusinessline.com,"
        "deccanherald.com,newindianexpress.com,theprint.in,scroll.in,bbc.com,bbc.co.uk,"
        "telegraphindia.com,deccanchronicle.com,tribuneindia.com,outlookindia.com,thestatesman.com,firstpost.com,"
        "moneycontrol.com,businesstoday.in,financialexpress.com,wionews.com,freepressjournal.in,indiatvnews.com,"
        "abplive.com,espncricinfo.com"
    )
    TIER_4_DOMAINS: str = (
        "facebook.com,twitter.com,x.com,instagram.com,youtube.com,tiktok.com,reddit.com,quora.com,medium.com,"
        "blogspot.com,wordpress.com,sharechat.com,t.me,telegram.me,whatsapp.com,pinterest.com,substack.com,kooapp.com"
    )

    # Storage
    ASYNC_DATABASE_URL: str = f"sqlite+aiosqlite:///{(BASE_DIR / 'factflow.db').as_posix()}"
    SQLITE_FALLBACK: bool = True

    # Queue / cache
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    CELERY_BROKER_URL: str = "redis://127.0.0.1:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://127.0.0.1:6379/0"
    USE_CELERY: bool = False

    # App
    BUILD_COMMIT: str = ""  # git commit of the running build, reported by /health
    SECRET_KEY: str = ""
    FRONTEND_URL: str = "http://localhost:3000"
    BACKEND_URL: str = "http://localhost:8000"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # Accounts: Sign in with Google (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET below). Everything a user checks or
    # connects is theirs alone. Sessions are HttpOnly cookies; only their SHA-256 is stored.
    ALLOWED_EMAILS: str = ""  # comma-separated; empty = anyone Google lets sign in (Testing mode: test users only)
    ADMIN_EMAILS: str = ""  # comma-separated; admins can run the benchmark and read system audit events
    SESSION_DAYS: int = 30
    # Firebase Authentication (docs/FIREBASE_SETUP.md): Google and email/password sign-in. Empty = switched off.
    FIREBASE_PROJECT_ID: str = ""
    # One-time sign-in codes by email. Empty user or password = switched off. For Gmail use an app password.
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 465  # 465 = TLS from the start; any other port uses STARTTLS
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""  # e.g. FactFlow <you@example.com>; empty = SMTP_USER
    # Free hosting sleeps after ~15 minutes without visitors, and a sleeping agent checks no mail. When set, the
    # backend requests this public URL (its own /health) every KEEP_ALIVE_MINUTES so it stays awake. One service
    # awake all month uses ~720 of the 750 free Render hours per workspace.
    KEEP_ALIVE_URL: str = ""
    KEEP_ALIVE_MINUTES: float = 10.0

    # Shown to users in the footer / navbar (must name the real provider)
    INFERENCE_PROVIDER: str = "Groq"

    # Pipeline behaviour
    DEEP_REASONING_THRESHOLD: float = 0.85
    MAX_REQUESTS_PER_MINUTE: int = 10
    MAX_CONCURRENT_CHECKS: int = 2  # fact-checks running at once; the rest queue (shared model rate limits)
    MAX_CLAIM_CHARS: int = 4000

    # Honest-uncertainty gate
    MIN_STRONG_SOURCES: int = 2  # independent tier 1-2 sources that agree with a verdict (agents/evidence_rules.py)
    SEARCH_CACHE_HOURS: float = 6.0  # a search that answered is reused for this long: same claim, same evidence
    MIN_VERDICT_CONFIDENCE: float = 0.6

    # Public registry / repeat detection
    REPEAT_WINDOW_DAYS: int = 7
    REPEAT_SIMILARITY: float = 85.0  # rapidfuzz token_set_ratio, 0-100
    REPEAT_CORPUS_SIZE: int = 500

    # Knowledge Base / Semantic Retrieval (RAG v1)
    # False skips KB retrieval entirely, so sentence-transformers/PyTorch is never imported.
    # Use on small hosts (e.g. Render free, 512 MB): loading the model there kills the process.
    KB_ENABLED: bool = True
    KB_SIMILARITY_THRESHOLD: float = 0.60
    KB_TOP_K: int = 5

    # Shield / inbox. Empty secrets keep the features that need them switched off (fail closed).
    APPROVAL_SECRET: str = ""  # signs approval tokens; at least 32 characters
    INBOX_USE_LLM: bool = True  # False = rules-only analysis (no model calls)
    INBOX_MAX_CLAIMS: int = 3
    INBOX_FACTCHECK_CONCURRENCY: int = 2
    # Upper bound for one inbox model call including retries; past it the analysis continues
    # rules-only (a rate-limited provider would otherwise be retried for over a minute).
    INBOX_LLM_TIMEOUT_SECONDS: float = 25.0
    MAX_INBOX_PER_MINUTE: int = 10
    ENABLE_LINK_EXPANSION: bool = False  # follow shortened links (HEAD only, SSRF-guarded)
    ENABLE_DNS_CHECKS: bool = False  # look up SPF and DMARC records of the sender's domain

    # Mail agent and read-only Gmail (docs/GMAIL_SETUP.md). Empty values keep Gmail disconnected.
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    # Empty = FRONTEND_URL + /api/mail/gmail/callback (the frontend forwards /api to this backend).
    GOOGLE_REDIRECT_URI: str = ""
    TOKEN_ENCRYPTION_KEY: str = ""  # Fernet key that encrypts stored OAuth tokens
    MAIL_POLL_ENABLED: bool = True
    MAIL_POLL_SECONDS: float = 45.0
    MAIL_FIRST_SYNC: int = 20  # on first connect, only the most recent messages
    MAIL_MAX_PER_SYNC: int = 50
    MAIL_AGENT_MAX_PER_MINUTE: int = 20
    # Acting on mail (Phase 3). Every outgoing message waits MAIL_SEND_DELAY_SECONDS so it can be undone.
    MAIL_SEND_DELAY_SECONDS: int = 120
    MAIL_APPROVAL_TTL_HOURS: int = 72  # how long a "Needs you" item from the mail agent stays open
    AUTO_REPLY_MAX_CHARS: int = 1200
    AUTO_SEND_MAX_PER_DAY: int = 20
    # Stop conditions and the behaviour monitor (services/agent_guard.py). AGENTS_PAUSED=true pauses every agent.
    AGENTS_PAUSED: bool = False
    MONITOR_MAX_SENDS_10MIN: int = 5  # more automatic messages than this in 10 minutes pauses the agent
    MONITOR_MAX_FILES_HOUR: int = 3  # files sent automatically in an hour
    MONITOR_MAX_RECIPIENTS_HOUR: int = 5  # different addresses written to automatically in an hour
    MONITOR_MAX_DANGEROUS_HOUR: int = 10  # dangerous emails arriving in an hour (an attack on the account)

    # Default-deny outbound network (services/egress.py): the backend may contact only these hosts ("." = suffix).
    # The app's own URLs (FRONTEND_URL, BACKEND_URL, KEEP_ALIVE_URL, GROQ_BASE_URL) are added automatically.
    EGRESS_MODE: Literal["enforce", "log", "off"] = "enforce"
    EGRESS_ALLOWED_HOSTS: str = (
        "api.groq.com,generativelanguage.googleapis.com,api.openai.com,"  # models
        "accounts.google.com,oauth2.googleapis.com,openidconnect.googleapis.com,www.googleapis.com,"
        "gmail.googleapis.com,"  # Google sign-in and Gmail
        "factchecktools.googleapis.com,newsapi.org,api.gdeltproject.org,www.bing.com,news.google.com,"  # evidence
        "api.twilio.com,.twilio.com,.twiliocdn.com,graph.facebook.com,.fbsbx.com,.whatsapp.net,.fbcdn.net"  # WhatsApp replies and media (Twilio and Meta CDNs)
    )
    # DuckDuckGo search runs through a library with its own HTTP stack that the egress guard cannot see, and its
    # engines refuse cloud servers anyway; it is off unless switched on here.
    DUCKDUCKGO_ENABLED: bool = False
    PDF_PARSE_TIMEOUT_SECONDS: float = 10.0  # PDF attachments are read in a separate process, killed after this  # messages the agent may queue on its own per user per 24 h; the rest wait for you
    MAX_FILE_BYTES: int = 10 * 1024 * 1024  # files in "My files" that the agent may send
    MAX_FILES_PER_USER: int = 50
    MAIL_SENT_SCAN_PER_SYNC: int = 20  # sent messages checked for leaks per sync
    DIGEST_HOURS: int = 24

    # Allow-listed URLs for user-facing "checks to do" (never model-generated)
    GOOGLE_SEARCH_URL: str = "https://www.google.com/search?q="
    REVERSE_IMAGE_SEARCH_URL: str = "https://lens.google.com/"
    PIB_FACTCHECK_URL: str = "https://factcheck.pib.gov.in"

    # Sandbox assistant demo (must default to False, required for vulnerable mode)
    ALLOW_VULNERABLE_DEMO: bool = False

    # WhatsApp checks (docs/WHATSAPP_SETUP.md). Missing values keep the webhook closed (503); the app still starts.
    WHATSAPP_PROVIDER: Literal["twilio", "meta"] = "twilio"
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""  # also the key that signs Twilio's webhook requests
    TWILIO_WHATSAPP_FROM: str = ""  # e.g. +14155238886 (the Twilio sandbox number)
    # Meta WhatsApp Cloud API (WHATSAPP_PROVIDER=meta, always webhook): Meta calls /api/whatsapp/webhook.
    META_APP_SECRET: str = ""  # App settings > Basic > App secret; signs webhooks (X-Hub-Signature-256)
    META_ACCESS_TOKEN: str = ""  # a System User token with whatsapp_business_messaging (the API Setup one lasts 24 h)
    META_PHONE_NUMBER_ID: str = ""  # WhatsApp > API Setup > Phone number ID (not the phone number)
    META_VERIFY_TOKEN: str = ""  # any secret string; typed into Meta's webhook settings for the handshake
    META_DISPLAY_NUMBER: str = ""  # the number people message, shown on the site, e.g. +1 555 123 4567
    META_GRAPH_VERSION: str = "v23.0"
    PUBLIC_BASE_URL: str = ""  # the public https origin the provider calls, e.g. https://abc.example
    WHATSAPP_HASH_SALT: str = ""  # salts the SHA-256 of sender numbers; at least 16 characters
    WHATSAPP_MAX_PER_HOUR: int = 10  # checks per sender
    WHATSAPP_MAX_TEXT_CHARS: int = 4096
    WHATSAPP_MAX_MEDIA_BYTES: int = 5 * 1024 * 1024
    # How messages arrive. "webhook": Twilio calls /api/whatsapp/webhook (signed). "poll": the server asks
    # Twilio's REST API for new inbound messages every WHATSAPP_POLL_SECONDS (for accounts, like the Twilio
    # trial sandbox, where the webhook cannot be set). Both feed the same checks.
    WHATSAPP_INBOUND: Literal["webhook", "poll"] = "webhook"
    WHATSAPP_POLL_SECONDS: float = 4.0
    WHATSAPP_POLL_LOOKBACK_SECONDS: int = 120  # after a restart, answer messages this recent that were never answered
    TWILIO_JOIN_CODE: str = ""  # the sandbox join phrase shown to people (e.g. "join blue-tiger"); display only
    # True: only numbers linked to an account are checked. False: anyone may check (rate-limited, results are
    # owned by no account, the verdict page is shared so the link opens); linking still adds checks to a dashboard.
    WHATSAPP_REQUIRE_LINK: bool = True
    WHATSAPP_VOICE: bool = True  # transcribe voice notes (Groq Whisper) and check what was said
    WHATSAPP_TRANSCRIBE_MODEL: str = "whisper-large-v3-turbo"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
