"""One-off helper used on 2026-12-19: light-theme colour fixes, sentence-case labels and tx() wrapping for the screens
that still had English hard-coded (R5.1). Kept so the change can be reviewed and re-run; it is idempotent.

    python scripts/i18n-wrap.py            (from frontend/)
"""
import html
import io
import json
import os
import re
import sys

FILES = ["pages/shield/index.js", "pages/shield/report/[id].js", "pages/shield/approvals.js", "pages/settings.js",
         "pages/about.js", "pages/tracker.js", "pages/incidents.js", "pages/compose.js", "pages/shield/advanced/audit.js",
         "pages/shield/tasks.js", "pages/shield/digest.js", "pages/review.js", "pages/accuracy.js",
         "components/shield/VisibleVsAiReads.js", "components/agent/OutgoingQueue.js", "components/agent/AlertsList.js",
         "components/agent/GmailBanner.js", "components/IncidentCard.js", "components/VerdictCard.js",
         "components/ArchitectureDiagram.js", "components/shield/ShieldBadge.js", "components/MythVsFact.js",
         "components/ShareCorrection.js", "components/HonestUncertainty.js", "components/ResultAlert.js",
         "components/AgentProgress.js"]

# ---------------------------------------------------------------- 1. light-theme colours (dark boxes with dark text)
COLOURS = {
    "components/ArchitectureDiagram.js": [
        ('  nano: ["#2563eb", "#6EA2FF", "#0D1220"],', '  nano: ["#2563eb", "#1d4ed8", "#eff6ff"],'),
        ('  ultra: ["#e11d2e", "#FF6B6B", "#1A0709"],', '  ultra: ["#e11d2e", "#be123c", "#fff1f2"],'),
        ('  gate: ["#E8B400", "#F2CF5B", "#17130A"],', '  gate: ["#ca8a04", "#a16207", "#fefce8"],'),
        ('  src: ["#71717a", "#A8A8BC", "#ffffff"],', '  src: ["#71717a", "#52525b", "#ffffff"],'),
        ('  shield: ["#B04FD0", "#D08BE8", "#150A1A"],', '  shield: ["#9333ea", "#7e22ce", "#faf5ff"],'),
        ('  ok: ["#16a34a", "#5CF0A6", "#07160E"],', '  ok: ["#16a34a", "#15803d", "#f0fdf4"],'),
        ('  wait: ["#ea580c", "#FF9A4D", "#1A0F06"],', '  wait: ["#ea580c", "#c2410c", "#fff7ed"],'),
        ('  block: ["#e11d2e", "#FF6B6B", "#1A0709"],', '  block: ["#e11d2e", "#be123c", "#fff1f2"],'),
        ('  agent: ["#e11d2e", "#FF6B6B", "#1A0709"],', '  agent: ["#e11d2e", "#be123c", "#fff1f2"],'),
        ('const IDLE = "#34344A";', 'const IDLE = "#a1a1aa";'),
        ('"#3A3A50"', '"#d4d4d8"'), ('"#C8C8D6"', '"#52525b"'), ('letterSpacing="0.4"', 'letterSpacing="0"'),
    ],
    "components/IncidentCard.js": [('background: "#1A2C1A"', 'background: "#f0fdf4"'),
                                   ('boxShadow: "0 0 24px rgba(225,29,46,0.35)"', 'boxShadow: "0 8px 20px -10px rgba(225,29,46,0.5)"')],
    "pages/tracker.js": [('background: "rgba(17,17,24,0.92)"', 'background: "rgba(255,255,255,0.97)"')],
}

# ---------------------------------------------------------------- 2. sentence case instead of tracked capitals
ACR = {w: w for w in "AI API ATS UPI KYC OTP ID IDS URL URLS PDF QR SMS HTML CSS DNS SPF DMARC DKIM LLM PIB MHA CVE JSON "
                     "CSV RAG KB IP FAQ EN HI TE UNESCO GDELT UTC IST PM UI".split()}
ACR.update({"OAUTH": "OAuth", "FACTFLOW": "FactFlow", "WHATSAPP": "WhatsApp", "GMAIL": "Gmail", "GOOGLE": "Google",
            "NEWSAPI": "NewsAPI", "DUCKDUCKGO": "DuckDuckGo", "GROQ": "Groq", "GEMINI": "Gemini", "TELUGU": "Telugu",
            "HINDI": "Hindi", "ENGLISH": "English", "NANO": "Nano", "ULTRA": "Ultra", "INDIA": "India", "FLO": "Flo"})


def sentence(text):
    out, first = [], True
    for w in text.split(" "):
        core = re.sub(r"[^A-Za-z0-9-]", "", w)
        if not re.search(r"[A-Za-z]", w):
            out.append(w)
            continue
        if core.upper() in ACR:
            out.append(w.replace(core, ACR[core.upper()]))
        else:
            parts = core.split("-")
            new = "-".join((p[:1].upper() + p[1:].lower()) if (first and i == 0) else ACR.get(p.upper(), p.lower())
                           for i, p in enumerate(parts))
            out.append(w.replace(core, new))
        first = False
    return " ".join(out)


def all_caps(t):
    s = t.strip()
    return len(s) >= 4 and re.search(r"[A-Z]{2}", s) and not re.search(r"[a-z]", s) and re.search(r"[ \-]", s)


TRACK = re.compile(r"\s*\btracking-(?:\[[^\]]+\]|(?:wide|wider|widest)\b)")


def fix_class(cls):
    c = TRACK.sub("", cls)
    if not re.search(r"\b(pill|rounded|border|bg-)", c):
        c = re.sub(r"\s*\buppercase\b", "", c)
    return c


# ---------------------------------------------------------------- 3. tx() around English on the screen
ENT = {"&rsquo;": "’", "&lsquo;": "‘", "&ldquo;": "“", "&rdquo;": "”", "&apos;": "'", "&quot;": '"', "&amp;": "&",
       "&nbsp;": "\u00a0", "&mdash;": "—", "&ndash;": "–", "&rarr;": "→", "&larr;": "←", "&middot;": "·",
       "&hellip;": "…", "&#39;": "'"}
CODEISH = re.compile(r"[;={}]|=>|&&|\|\||\breturn\b|\bconst\b|\bfunction\b|//|\.map\(|\)\s*[?:]|^\s*[?:)]")
# text between a JSX tag end and the next tag start: '>' after a tag-ish character, '<' before '/' or a letter
JSX_TEXT = re.compile(r'(?<=[A-Za-z0-9"\'}/])>([^<>{}]*[A-Za-z][^<>{}]*)<(?=[/A-Za-z])')


def unent(t):
    for k, v in ENT.items():
        t = t.replace(k, v)
    return t


def jsx_ok(raw):
    t = re.sub(r"\s+", " ", raw).strip()
    if CODEISH.search(raw) or not re.search(r"[A-Za-z]{2}", t):
        return False
    return not re.fullmatch(r"[A-Z0-9_\-·.:/%#() ]{1,5}", t)


def wrap_file(s, collected):
    def jsx(m):
        raw = m.group(1)
        if not jsx_ok(raw):
            return m.group(0)
        tag_open = s.rfind("<", 0, m.start())
        if re.match(r"<(code|pre|style|script|title)\b", s[tag_open:tag_open + 8] or ""):
            return m.group(0)
        t = unent(re.sub(r"\s+", " ", raw).strip())
        if all_caps(t):
            t = sentence(t)
        head, tail = raw[: len(raw) - len(raw.lstrip())], raw[len(raw.rstrip()):]
        lead = '{" "}' if head and "\n" not in head else ""
        trail = '{" "}' if tail and "\n" not in tail else ""
        collected.add(t)
        return ">" + lead + "{tx(" + json.dumps(t, ensure_ascii=False) + ")}" + trail + "<"

    s = JSX_TEXT.sub(jsx, s)

    def attr(m):
        t = unent(m.group(2))
        collected.add(t)
        return f"{m.group(1)}={{tx({json.dumps(t, ensure_ascii=False)})}}"

    s = re.sub(r'\b(placeholder|aria-label|title|alt)="([^"]*[A-Za-z]{3}[^"]*)"', attr, s)

    def toast(m):
        collected.add(m.group(2))
        return f"toast.{m.group(1)}(tx({json.dumps(m.group(2), ensure_ascii=False)})"

    s = re.sub(r'toast\.(success|error)\(\s*"([^"\n]+)"', toast, s)
    return s


def ensure_import(s):
    if re.search(r"\btx\(", s) is None:
        return s
    m = re.search(r'import \{([^}]*)\} from "@/lib/i18n";', s)
    if m:
        if re.search(r"\btx\b", m.group(1)):
            return s
        return s.replace(m.group(0), 'import {' + m.group(1).rstrip() + ', tx } from "@/lib/i18n";', 1)
    last = list(re.finditer(r"^import [^\n]+;\n", s, re.M))[-1]
    return s[:last.end()] + 'import { tx } from "@/lib/i18n";\n' + s[last.end():]


def main(out_path):
    collected = set()
    for f in FILES:
        if not os.path.exists(f):
            continue
        s = io.open(f, encoding="utf-8").read()
        for a, b in COLOURS.get(f, []):
            s = s.replace(a, b)
        if f == "components/ArchitectureDiagram.js":
            s = re.sub(r'fontFamily="(Space Grotesk|Inter), sans-serif"', 'fontFamily="Geist, system-ui, sans-serif"', s)
            s = s.replace('fontFamily="JetBrains Mono, monospace"', 'fontFamily="Geist Mono, ui-monospace, monospace"')
            s = re.sub(r'title: "([A-Z]{4,})"', lambda m: f'title: "{m.group(1).capitalize()}"', s)
        s = re.sub(r'className="([^"]*)"', lambda m: f'className="{fix_class(m.group(1))}"', s)
        s = re.sub(r"className=\{`([^`]*)`\}", lambda m: "className={`" + fix_class(m.group(1)) + "`}", s)
        s = re.sub(r'\b(title|label|heading|tab|name|caption)\s*:\s*"([^"\n]+)"',
                   lambda m: f'{m.group(1)}: "{sentence(m.group(2))}"' if all_caps(m.group(2)) else m.group(0), s)
        s = wrap_file(s, collected)
        s = ensure_import(s)
        io.open(f, "w", encoding="utf-8", newline="").write(s)
    io.open(out_path, "w", encoding="utf-8").write(json.dumps(sorted(collected), ensure_ascii=False, indent=0))
    print(f"phrases: {len(collected)}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tx-phrases.json")


# ---------------------------------------------------------------- 4. second pass: sentences held in code
# confirm() and prompt() texts, toast and status messages, option labels, error texts, props such as label="..."
SENTENCE = re.compile(r'(?<![\w.$])"([A-Z][^"\n\\]*[a-z][^"\n\\]*\s[^"\n\\]*)"')
NOT_BEFORE = re.compile(r'(className=|className:\s*|console\.\w+\(\s*|from\s+|import\s+|href=|key=|id=|type=|===\s*|!==\s*|==\s*|case\s+|'
                        r'\.includes\(\s*|new Error\(\s*|setFilter\(\s*|\b(reason|subject|mode|status|kind|value|role|provider|language|source|'
                        r'method|format|font\w*|d|path|cx|cy|fill|stroke|transform|viewBox|xmlns|rel|target|lang|htmlFor|name|src|srcSet|sizes)\s*[:=]\s*\{?\s*)$')


def wrap_sentences(s, collected):
    out, last = [], 0
    for m in SENTENCE.finditer(s):
        t = m.group(1)
        before = s[max(0, m.start() - 60):m.start()]
        line_start = s.rfind("\n", 0, m.start()) + 1
        if NOT_BEFORE.search(before) or s[max(0, m.start() - 3):m.start()] == "tx(" or "://" in t or "@" in t \
                or s[line_start:m.start()].lstrip().startswith(("//", "*", "import")):
            continue
        # a JSX attribute (label="...") needs braces; anything else is plain JavaScript
        rep = "tx(" + json.dumps(t, ensure_ascii=False) + ")"
        if re.search(r"\b[a-zA-Z-]+=$", s[max(0, m.start() - 30):m.start()]):
            rep = "{" + rep + "}"
        out.append(s[last:m.start()] + rep)
        last = m.end()
        collected.add(t)
    out.append(s[last:])
    return "".join(out)


# JSX text that follows an expression or icon, e.g.  {icon}\n   Sign out everywhere\n  </button>
AFTER_EXPR = re.compile(r'(?<=\})(\s*\n\s*)([A-Z][a-z][^<>{}\n;=]*[a-z.!?])(\s*\n\s*)(?=</)')


def wrap_after_expr(s, collected):
    def rep(m):
        t = m.group(2).strip()
        if re.search(r"\b(return|const|let|if|else)\b", t):
            return m.group(0)
        collected.add(t)
        return m.group(1) + "{tx(" + json.dumps(t, ensure_ascii=False) + ")}" + m.group(3)
    return AFTER_EXPR.sub(rep, s)


def second_pass(out_path):
    collected = set()
    for f in FILES + ["components/StatsBar.js"]:
        if not os.path.exists(f):
            continue
        s = io.open(f, encoding="utf-8").read()
        s = wrap_after_expr(wrap_sentences(s, collected), collected)
        s = ensure_import(s)
        io.open(f, "w", encoding="utf-8", newline="").write(s)
    io.open(out_path, "w", encoding="utf-8").write(json.dumps(sorted(collected), ensure_ascii=False, indent=0))
    print(f"second pass phrases: {len(collected)}")


# ---------------------------------------------------------------- 5. third pass: tags closed on their own line, more props
EXTRA_FILES = ["components/LiveFeed.js", "components/StatsBar.js"]
LINE_TAG_TEXT = re.compile(r'(\n[ \t]*>)([^<>{}]*[A-Za-z][^<>{}]*)<(?=[/A-Za-z])')
AFTER_SELF_CLOSE = re.compile(r'(/>)([ \t]+[A-Za-z][^<>{}\n]*?)(\s*\n\s*)(?=</)')


def third_pass(out_path):
    collected = set()

    def wrap(t):
        t = unent(re.sub(r"\s+", " ", t).strip())
        if all_caps(t):
            t = sentence(t)
        collected.add(t)
        return "{tx(" + json.dumps(t, ensure_ascii=False) + ")}"

    for f in FILES + EXTRA_FILES:
        if not os.path.exists(f):
            continue
        s = io.open(f, encoding="utf-8").read()
        s = LINE_TAG_TEXT.sub(lambda m: m.group(0) if not jsx_ok(m.group(2)) else
                              m.group(1) + "\n" + " " * 0 + wrap(m.group(2)) + "\n<", s)
        s = AFTER_SELF_CLOSE.sub(lambda m: m.group(0) if not jsx_ok(m.group(2)) else
                                 m.group(1) + '{" "}' + wrap(m.group(2)) + m.group(3), s)
        s = re.sub(r'\b(kicker|sub|label|hint|description|note|heading)="([^"]*[A-Za-z]{3}[^"]*)"',
                   lambda m: f"{m.group(1)}={wrap(m.group(2))}", s)
        s = ensure_import(s)
        io.open(f, "w", encoding="utf-8", newline="").write(s)
    io.open(out_path, "w", encoding="utf-8").write(json.dumps(sorted(collected), ensure_ascii=False, indent=0))
    print(f"third pass phrases: {len(collected)}")
