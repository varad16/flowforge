#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/.."

echo "==> FlowForge setup"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt

[ ! -f .env ] && cp .env.example .env && echo "==> Created .env (mock mode)"

cd frontend && npm install && cd ..

echo "==> Done. Next:"
echo "   cd backend && uvicorn main:app --reload"
echo "   cd frontend && npm run dev"
