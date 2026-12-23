#!/usr/bin/env python3
"""Importa a narrativa de "O Fio Partido" (arcos, capítulos, lore, elenco extra).

Uso:
    .venv/bin/python import_narrativa.py                  # data.dev.db
    .venv/bin/python import_narrativa.py --db data.db
    .venv/bin/python import_narrativa.py --file seeds/fio_partido_narrativa.json

Idempotente: fatos de lore são deduplicados por texto; personagens e a história
são atualizados no lugar.
"""

import argparse
import json
import os
import time

import db

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FILE = os.path.join(HERE, "seeds", "fio_partido_narrativa.json")


def upsert_world(conn, name, synopsis, now):
    row = conn.execute("SELECT id FROM worlds WHERE name=?", (name,)).fetchone()
    if row:
        conn.execute(
            "UPDATE worlds SET description=? WHERE id=?", (synopsis, row["id"])
        )
        return row["id"]
    return conn.execute(
        "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
        (name, synopsis, now),
    ).lastrowid


def import_lore(conn, world_id, lore):
    added = 0
    for item in lore:
        text = (item.get("text") or "").strip()
        if not text:
            continue
        exists = conn.execute(
            "SELECT id FROM world_facts WHERE world_id=? AND text=?",
            (world_id, text),
        ).fetchone()
        if exists:
            continue
        conn.execute(
            "INSERT INTO world_facts (world_id, text, keys, created_at)"
            " VALUES (?,?,?,?)",
            (world_id, text, item.get("keys", ""), time.time()),
        )
        added += 1
    return added


def upsert_character(conn, world_id, data, now):
    row = conn.execute(
        "SELECT id FROM characters WHERE name=? AND world_id=?",
        (data["name"], world_id),
    ).fetchone()
    fields = {
        "kind": "npc",
        "tagline": data.get("tagline", ""),
        "description_public": data.get("tagline", ""),
        "appearance": data.get("appearance", ""),
        "personality": data.get("personality", ""),
        "backstory": data.get("backstory", ""),
        "speech_style": data.get("speech_style", ""),
        "likes": data.get("likes", ""),
        "dislikes": data.get("dislikes", ""),
        "fears": data.get("fears", ""),
        "secrets": data.get("secrets", ""),
        "tags": data.get("tags", ""),
        "visual_prompt": data.get("visual_prompt", ""),
        "avatar": data.get("avatar", ""),
    }
    if row:
        sets = ", ".join(f"{k}=?" for k in fields)
        conn.execute(
            f"UPDATE characters SET {sets} WHERE id=?",
            (*fields.values(), row["id"]),
        )
        return row["id"], False
    cols = ", ".join(fields)
    marks = ",".join("?" for _ in fields)
    cid = conn.execute(
        f"INSERT INTO characters ({cols}, name, world_id, created_at)"
        f" VALUES ({marks},?,?,?)",
        (*fields.values(), data["name"], world_id, now),
    ).lastrowid
    return cid, True


def update_story(conn, title, data):
    row = conn.execute("SELECT id FROM stories WHERE title=?", (title,)).fetchone()
    if not row:
        return None
    narrative = json.dumps(
        {
            "premise": data.get("premise", ""),
            "rules": data.get("rules", []),
            "arcs": data.get("arcs", []),
            "scenes": data.get("scenes", []),
            "start": data.get("start", {}),
            "economy": data.get("economy", {}),
        },
        ensure_ascii=False,
    )
    conn.execute(
        "UPDATE stories SET synopsis=?, description=?, rating=?, tags=?,"
        " narrative=? WHERE id=?",
        (
            data.get("synopsis", ""),
            data.get("logline", ""),
            data.get("rating", "18+"),
            json.dumps(data.get("tags", []), ensure_ascii=False),
            narrative,
            row["id"],
        ),
    )
    return row["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(HERE, "data.dev.db"))
    ap.add_argument("--file", default=DEFAULT_FILE)
    args = ap.parse_args()

    db.DB_PATH = args.db
    db.init()
    with open(args.file, encoding="utf-8") as fh:
        data = json.load(fh)

    conn = db.connect()
    now = time.time()
    world_id = upsert_world(
        conn, data.get("world", "Gwang — O Fio Partido"), data.get("synopsis", ""), now
    )
    lore_added = import_lore(conn, world_id, data.get("lore", []))
    chars = []
    for extra in data.get("cast_extra", []):
        cid, created = upsert_character(conn, world_id, extra, now)
        chars.append((extra["name"], cid, "novo" if created else "atualizado"))
    story_id = update_story(conn, data.get("story_title", "O Fio Partido"), data)
    conn.commit()
    conn.close()

    print(f"banco: {args.db}")
    print(f"mundo #{world_id} · fatos novos: {lore_added}")
    for name, cid, state in chars:
        print(f"personagem {name} #{cid} ({state})")
    print(f"história #{story_id} · {len(data.get('arcs', []))} atos · "
          f"{sum(len(a.get('chapters', [])) for a in data.get('arcs', []))} capítulos · "
          f"{len(data.get('scenes', []))} cenas")


if __name__ == "__main__":
    main()
