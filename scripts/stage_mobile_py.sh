#!/usr/bin/env bash
# Monta o diretorio Python que o serious_python empacota no APK (modo celular).
# Copia o motor real de server/ + shims de mobile/shim/ + mobile_main.py.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/app/build/mobile_py}"

rm -rf "$OUT"
mkdir -p "$OUT"

cp -f "$ROOT/mobile/mobile_main.py" "$OUT/mobile_main.py"
cp -R "$ROOT/mobile/shim" "$OUT/shim"

# Motor Python puro (sem art.py/tts.py/thumbs.py: os shims cobrem esses).
SERVER_MODULES=(
  assistant.py aux.py commitments.py consistency.py db.py embeddings.py
  gpu_guard.py guard.py kagesekai.py knowledge.py llm.py main.py metrics.py
  npc_forge.py offscreen.py prompts.py quality.py repetition.py resolution.py
  story_scenes.py sync.py text_sanitize.py world_pack.py world_voices.py worldcheck.py
)
for mod in "${SERVER_MODULES[@]}"; do
  cp -f "$ROOT/server/$mod" "$OUT/$mod"
done

# Dados iniciais que o app pode importar offline (catálogo KAGESEKAI e seeds).
if [ -d "$ROOT/server/seeds" ]; then
  cp -R "$ROOT/server/seeds" "$OUT/seeds"
fi

echo "[mobile-py] pacote pronto em $OUT"
find "$OUT" -maxdepth 2 -type f | sort | sed "s|$OUT/||"
