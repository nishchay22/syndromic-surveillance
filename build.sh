#!/usr/bin/env bash
# ── build.sh ─────────────────────────────────────────────────────────────────
# Render build script — runs during every deploy.
#
# 1. Upgrades pip.
# 2. Installs PyTorch CPU-only (saves ~1.5 GB vs the full CUDA bundle).
# 3. Installs the remaining project dependencies.
# 4. Seeds the database so the demo has data out of the box.
# ─────────────────────────────────────────────────────────────────────────────
set -o errexit  # exit on first error

echo "══════ Build started ══════"

# 1 ─ Upgrade pip
pip install --upgrade pip

# 2 ─ Install PyTorch CPU-only (~200 MB vs ~2 GB)
pip install torch --index-url https://download.pytorch.org/whl/cpu

# 3 ─ Install project dependencies (torch is already satisfied from above)
pip install -r requirements.txt

# 4 ─ Seed the database with mock data
#     The seed script is idempotent-ish (it appends data), so you may want
#     to skip this on subsequent deploys.  For a first deploy / demo this
#     is convenient.
echo "══════ Seeding database ══════"
python -m scripts.seed_data

echo "══════ Build complete ══════"
