"""Create backend/.env and frontend/.env.local from the examples, if they do not exist yet, and fill the local-only
secrets (SECRET_KEY, APPROVAL_SECRET, TOKEN_ENCRYPTION_KEY, WHATSAPP_HASH_SALT) with fresh random values.
Never overwrites an existing file and never prints a value. API keys (Groq, Gemini, ...) stay empty: add your own.

Usage: python scripts/init_env.py   (run by setup.ps1 / setup.sh)
"""
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fernet_key() -> str:
    import base64

    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()


GENERATED = {
    "SECRET_KEY": lambda: secrets.token_urlsafe(48),
    "APPROVAL_SECRET": lambda: secrets.token_urlsafe(48),
    "TOKEN_ENCRYPTION_KEY": fernet_key,
    "WHATSAPP_HASH_SALT": lambda: secrets.token_urlsafe(24),
}
PLACEHOLDER = re.compile(r"^(|generate_.*|your_.*)$")


def backend() -> None:
    env, example = ROOT / "backend" / ".env", ROOT / "backend" / ".env.example"
    if env.exists():
        print("backend/.env exists: left as it is")
        return
    lines = []
    for line in example.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Z_]+)=(.*)$", line)
        if m and m.group(1) in GENERATED and PLACEHOLDER.match(m.group(2).strip()):
            line = f"{m.group(1)}={GENERATED[m.group(1)]()}"
        lines.append(line)
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"backend/.env created with fresh local secrets ({', '.join(GENERATED)}); add your API keys to it")


def frontend() -> None:
    env, example = ROOT / "frontend" / ".env.local", ROOT / "frontend" / ".env.local.example"
    if env.exists():
        print("frontend/.env.local exists: left as it is")
        return
    text = re.sub(r"^NEXT_PUBLIC_API_URL=.*$", "NEXT_PUBLIC_API_URL=http://localhost:8000", example.read_text(encoding="utf-8"),
                  flags=re.MULTILINE)
    env.write_text(text, encoding="utf-8")
    print("frontend/.env.local created (backend at http://localhost:8000)")


if __name__ == "__main__":
    backend()
    frontend()
    sys.exit(0)
