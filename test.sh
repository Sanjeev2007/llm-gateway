#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Checking backend code"
uv run --directory "$ROOT_DIR/backend" ruff check .

echo "==> Running backend tests"
uv run --directory "$ROOT_DIR/backend" pytest

echo "==> Checking survey chat code"
uv run --directory "$ROOT_DIR/demo/survey_chat" ruff check .

echo "==> Running survey chat tests"
uv run --directory "$ROOT_DIR/demo/survey_chat" pytest

echo "==> Checking frontend types"
npm --prefix "$ROOT_DIR/frontend" run typecheck

echo "==> Running frontend tests"
npm --prefix "$ROOT_DIR/frontend" test
