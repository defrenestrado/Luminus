#!/usr/bin/env python3
"""Semeia a história "O Fio Partido" no banco do Luminus.

Uso:
    .venv/bin/python seed_fio_partido.py                 # data.dev.db
    .venv/bin/python seed_fio_partido.py --db data.db    # banco principal
    .venv/bin/python seed_fio_partido.py --opening ../kagesekai/CAPITULO_01_O_PREGAO.md

Idempotente: reexecutar atualiza mundo, personagens e história em vez de duplicar.
A abertura é lida do capítulo 1 (markdown) quando o caminho existe; senão usa o
texto curto de `seeds/fio_partido.json` como fallback.
"""

import argparse
import json
import os
import time

import db

HERE = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(HERE, "seeds", "fio_partido.json")
DEFAULT_OPENING = os.path.join(
    os.path.dirname(os.path.dirname(HERE)),
    "kagesekai",
    "CAPITULO_01_O_PREGAO.md",
)


def load_seed():
    with open(SEED, encoding="utf-8") as fh:
        return json.load(fh)


def opening_from_markdown(path):
    """Extrai só o corpo do capítulo (descarta cabeçalho e nota de continuidade)."""
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return ""
    parts = text.split("\n---\n")
    body = parts[1] if len(parts) > 1 else text
    cut = body.find("### Nota de continuidade")
    if cut != -1:
        body = body[:cut]
    return body.strip()


def upsert_world(conn, data):
    row = conn.execute(
        "SELECT id FROM worlds WHERE name=?", (data["name"],)
    ).fetchone()
    if row:
        conn.execute(
            "UPDATE worlds SET description=? WHERE id=?",
            (data["description"], row["id"]),
        )
        return row["id"]
    return conn.execute(
        "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
        (data["name"], data["description"], time.time()),
    ).lastrowid


def upsert_character(conn, world_id, data, now):
    row = conn.execute(
        "SELECT id FROM characters WHERE name=? AND world_id=?",
        (data["name"], world_id),
    ).fetchone()
    fields = {
        "tagline": data.get("tagline", ""),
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
        "description_public": data.get("tagline", ""),
    }
    if row:
        sets = ", ".join(f"{k}=?" for k in fields)
        conn.execute(
            f"UPDATE characters SET {sets} WHERE id=?",
            (*fields.values(), row["id"]),
        )
        return row["id"]
    cols = ", ".join(fields)
    marks = ",".join("?" for _ in fields)
    return conn.execute(
        f"INSERT INTO characters (kind, name, world_id, created_at, {cols})"
        f" VALUES ('npc',?,?,?,{marks})",
        (data["name"], world_id, now, *fields.values()),
    ).lastrowid


def upsert_story(conn, world_id, data, cast_ids, cast_map, opening, now):
    row = conn.execute(
        "SELECT id FROM stories WHERE title=?", (data["title"],)
    ).fetchone()
    values = (
        world_id,
        data["description"],
        data.get("rating", "sfw"),
        json.dumps(data.get("tags", []), ensure_ascii=False),
        data.get("cover", ""),
        opening,
        json.dumps(cast_ids),
        json.dumps(cast_map),
        cast_ids[0] if cast_ids else None,
        data.get("visibility", "private"),
        data.get("synopsis", ""),
    )
    if row:
        conn.execute(
            "UPDATE stories SET world_id=?, description=?, rating=?, tags=?,"
            " cover=?, opening=?, cast_ids=?, cast_map=?, default_character_id=?,"
            " visibility=?, synopsis=? WHERE id=?",
            (*values, row["id"]),
        )
        return row["id"]
    return conn.execute(
        "INSERT INTO stories (world_id, description, rating, tags, cover,"
        " opening, cast_ids, cast_map, default_character_id, visibility,"
        " synopsis, title, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (*values, data["title"], now),
    ).lastrowid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(HERE, "data.dev.db"))
    ap.add_argument("--opening", default=DEFAULT_OPENING)
    args = ap.parse_args()

    db.DB_PATH = args.db
    db.init()
    conn = db.connect()
    seed = load_seed()
    now = time.time()

    opening = opening_from_markdown(args.opening)
    if not opening:
        opening = seed["story"].get("opening_fallback", "")

    world_id = upsert_world(conn, seed["world"])
    ids = {}
    for char in seed["characters"]:
        ids[char["key"]] = upsert_character(conn, world_id, char, now)
    cast_ids = list(ids.values())
    cast_map = {key: cid for key, cid in ids.items()}
    story_id = upsert_story(
        conn, world_id, seed["story"], cast_ids, cast_map, opening, now
    )
    conn.commit()
    conn.close()
    print(f"banco: {args.db}")
    print(f"mundo #{world_id} · personagens {ids} · história #{story_id}")
    print(f"abertura: {len(opening)} caracteres")


if __name__ == "__main__":
    main()
