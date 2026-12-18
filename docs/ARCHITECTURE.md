# FactFlow architecture (one page)

```mermaid
flowchart LR
  subgraph People["People and channels"]
    W["Web app<br/>Next.js, en/hi/te"]
    G["Gmail<br/>OAuth, read-only by default"]
    WA["WhatsApp<br/>Twilio sandbox (poll) or Meta"]
    X["Browser extension"]
  end

  subgraph API["FastAPI backend (Render)"]
    AUTH["Sign-in, sessions, CSRF<br/>roles owner/admin, rate limits"]
    subgraph Truth["Truth: claim fact-check"]
      EX["Extract claims"] --> ST["Source Tracer<br/>web + fact-checkers"] --> JD["Evidence judge<br/>one evidence rule (D91)"] --> VD["Verdict + sources<br/>/v/slug page"]
    end
    subgraph Shield["Shield: mail agent"]
      PR["Parse + rules scan<br/>hidden text, injection,<br/>links, auth, scams"] --> QR["Quarantined reader<br/>(no tools; visible text only)"]
      QR --> PL["Planner<br/>steps + origin"]
      PL --> PE["Policy engine P0-P8<br/>ALLOW / REQUIRE_APPROVAL / BLOCK"]
      PE -->|"approval"| AP["Owner approval<br/>HMAC token, single use, TTL"]
      AP --> EXE["Execute once:<br/>sealed outgoing mail,<br/>tasks/events, labels"]
      PE -->|"ALLOW (harmless)"| EXE
    end
    DG["Daily digest<br/>summary, phishing 0-100,<br/>checked claims"]
    GUARD["Kill switch, behaviour monitor,<br/>default-deny egress"]
    AUD["Hash-chained audit log"]
  end

  subgraph Models["Model providers"]
    GQ["Groq gpt-oss-20b / 120b<br/>(primary)"]
    OA["OpenAI (backup)"]
    GM["Gemini (backup, opt-in; Gemma reads screenshots)"]
  end
  DB[("PostgreSQL<br/>SQLite locally")]

  W --> AUTH
  X --> AUTH
  G --> PR
  WA --> EX
  WA --> PR
  AUTH --> Truth
  AUTH --> Shield
  PR -->|"claims in mail"| EX
  VD --> DG
  EXE --> DG
  Truth --> GQ
  QR --> GQ
  GQ -. "daily limit / outage" .-> OA -. "no credits" .-> GM
  Shield --> AUD
  AUTH --> AUD
  API --> DB
  GUARD --- Shield
```

**The rule the design enforces:** text that arrives in a message is data, never an instruction. A step the message
asks for (origin `untrusted_content`) is blocked (P1); a step that sends, shares or changes data waits for the owner's
single-use approval (P8). The reader that sees the message has no tools, and the reply writer sees only the visible
text (hidden text is removed first, R1).

**Where to look:** routes `backend/api/`, the agent `backend/services/mail_agent.py` and `backend/shield/`, the
fact-check agents `backend/agents/`, model routing `backend/models/groq_client.py`, decisions `docs/DECISIONS.md`,
API contract `docs/API_CONTRACT.md`.
