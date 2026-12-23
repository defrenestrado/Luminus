#!/usr/bin/env python3
"""Importa os sprites de expressão do KAGESEKAI para o Luminus.

Cada NPC tem 10 (ou mais) PNGs transparentes de corpo inteiro/médio, um por
emoção (neutral, happy, sad, angry, surprised, etc.). O script baixa os
originais para `server/art/` e grava o mapa em `characters.portraits`, usado
pelo modo cena (visual novel) do app.

Uso:
    .venv/bin/python import_kagesekai_sprites.py --db data.db
    .venv/bin/python import_kagesekai_sprites.py --db data.dev.db
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
import urllib.request

from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
ART_DIR = os.path.join(BASE, "art")
MANIFEST = os.path.join(BASE, "seeds", "kagesekai", "sprites.json")

# Nomes iguais em mundos diferentes: mapeia só o personagem que recebeu sprites.
NAME_TO_IDS = {
    "Cinnamon": [108],
    "Lumi": [109],
    "Zebedeu": [110],
    "Violeta": [112],
    "Camélia": [113],
    "Dália": [114],
    "Peônia": [115],
    "Íris": [117],
    "Isolda Shi": [125],
    "Shi Lian": [126],
    "Ruri": [127],
    "Shi Varian": [128],
    "Nana": [129],
    "Milim": [130],
    "Zoiya": [131],
    "Helena Han": [132],
    "Anselmo": [133],  # o vigário de Fios da terra (id 111 é outro Anselmo)
    "Barley Feng": [134],
}


def download_png(url: str, dest: str, force: bool = False) -> bool:
    if not force and os.path.isfile(dest) and os.path.getsize(dest) > 1000:
        return False
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".tmp"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    with open(tmp, "wb") as fh:
        fh.write(data)
    try:
        im = Image.open(tmp)
        im.verify()
    except Exception:
        os.remove(tmp)
        raise
    os.replace(tmp, dest)
    return True


def import_db(db_path: str, force: bool = False) -> None:
    manifest = json.load(open(MANIFEST, encoding="utf-8"))
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    total_new = 0
    for name, variants in manifest["characters"].items():
        ids = NAME_TO_IDS.get(name)
        if not ids:
            print(f"[sprites] sem mapeamento para {name}")
            continue
        for cid in ids:
            row = conn.execute(
                "SELECT id, name, portraits FROM characters WHERE id=?", (cid,)
            ).fetchone()
            if not row:
                print(f"[sprites] personagem {name} id={cid} nao existe em {db_path}")
                continue
            if row["name"] != name:
                print(
                    f"[sprites] aviso: id={cid} e {row['name']!r}, esperado {name!r}"
                )
            try:
                portraits = json.loads(row["portraits"] or "{}")
            except Exception:
                portraits = {}
            if not isinstance(portraits, dict):
                portraits = {}
            downloaded = 0
            for key, info in variants.items():
                fname = f"ks_expr_{cid}_{key}.png"
                dest = os.path.join(ART_DIR, fname)
                try:
                    if download_png(info["url"], dest, force=force):
                        downloaded += 1
                    portraits[key] = "/art/" + fname
                except Exception as exc:  # noqa: BLE001
                    print(f"[sprites] falhou {name}/{key}: {exc}")
            conn.execute(
                "UPDATE characters SET portraits=? WHERE id=?",
                (json.dumps(portraits, ensure_ascii=False), cid),
            )
            total_new += downloaded
            print(
                f"[sprites] {name} (id={cid}): {len(portraits)} expressoes "
                f"({downloaded} baixadas agora)"
            )
    conn.commit()
    conn.close()
    print(f"[sprites] concluido em {db_path}: {total_new} imagens novas")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(BASE, "data.db"))
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    import_db(args.db, force=args.force)
    print(f"[sprites] tempo: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
