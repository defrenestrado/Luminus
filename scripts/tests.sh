#!/usr/bin/env bash
# Suíte de gate local: servidor (sem arte/GPU) + app.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-$ROOT/server/.venv/bin/python}"
FLUTTER="${FLUTTER:-flutter}"
if [ ! -x "$PYTHON" ]; then
  PYTHON="python3"
fi
if ! command -v "$FLUTTER" >/dev/null 2>&1; then
  LOCAL_FLUTTER="$HOME/development/flutter/bin/flutter"
  if [ -x "$LOCAL_FLUTTER" ]; then
    FLUTTER="$LOCAL_FLUTTER"
  fi
fi

cd "$ROOT/server"
"$PYTHON" -m unittest \
  test_resolution test_character_attributes test_chat_features \
  test_features_integration test_aux_scene test_world_pack test_packages \
  test_quality test_offscreen test_world_voices test_npc_forge test_guard \
  test_chat_regen test_chat_reliability test_sync test_chapters \
  test_consistency_feedback test_destiny test_session_report

cd "$ROOT/app"
"$FLUTTER" analyze
"$FLUTTER" test
