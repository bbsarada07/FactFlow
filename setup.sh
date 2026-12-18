#!/usr/bin/env bash
# One-command setup on Linux/macOS:  ./setup.sh         install everything
#                                    ./setup.sh test    install, then run every test suite
#                                    ./setup.sh run     install, then start backend and frontend
# Needs python3.11 and Node 20+. Never overwrites backend/.env or frontend/.env.local.
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"

echo "== Backend: virtual environment and packages"
cd "$root/backend"
[ -d venv ] || python3.11 -m venv venv
venv/bin/python -m pip install --quiet --upgrade pip
venv/bin/python -m pip install --quiet -r requirements.txt -r requirements-dev.txt

echo "== Environment files"
venv/bin/python "$root/scripts/init_env.py"

echo "== Frontend: packages"
cd "$root/frontend"
npm install --no-fund --no-audit

case "${1:-}" in
  test)
    (cd "$root/backend" && venv/bin/python -m pytest -q)
    (cd "$root/frontend" && npm run lint && npm test && npm run check:strings)
    ;;
  run)
    (cd "$root/backend" && venv/bin/python -m uvicorn main:app --port 8000) &
    cd "$root/frontend" && npm run dev
    ;;
esac
echo "Done. Backend: cd backend && venv/bin/python -m uvicorn main:app --port 8000   Frontend: cd frontend && npm run dev"
