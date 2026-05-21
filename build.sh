#!/usr/bin/env bash
# ── build.sh ─────────────────────────────────────────────────────────────────
# Render build script — runs during every deploy.
#
# 1. Upgrades pip.
# 2. Installs project dependencies (lightweight — no PyTorch).
# 3. Seeds the database so the demo has data out of the box.
# ─────────────────────────────────────────────────────────────────────────────
set -o errexit  # exit on first error

echo "══════ Build started ══════"

# 1 ─ Upgrade pip
pip install --upgrade pip

# 2 ─ Install project dependencies
pip install -r requirements.txt

# 3 ─ Seed the database with mock data
#     Runs only if DATABASE_URL is set (skipped gracefully otherwise).
if [ -n "$DATABASE_URL" ]; then
    echo "══════ Seeding database ══════"
    python -m scripts.seed_data || echo "⚠️  Seeding skipped (DB may not be ready yet)"
else
    echo "⚠️  DATABASE_URL not set — skipping seed"
fi

echo "══════ Build complete ══════"
