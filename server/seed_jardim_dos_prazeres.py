#!/usr/bin/env python3
"""Semeia a história "As Flores do Jardim dos Prazeres" no banco do Luminus.

Uso:
    .venv/bin/python seed_jardim_dos_prazeres.py --db data.db
    .venv/bin/python seed_jardim_dos_prazeres.py --db data.db --opening caminho.md

Idempotente: reexecutar atualiza mundo, personagens, lore e história em vez de duplicar.
"""

import argparse
import json
import os
import re
import time

import db

HERE = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(HERE, "seeds", "jardim_dos_prazeres.json")
DEFAULT_OPENING = os.path.join(
    os.path.dirname(os.path.dirname(HERE)),
    "kagesekai",
    "jardim_dos_prazeres",
    "PACOTE_JARDIM_DOS_PRAZERES.md",
)


def load_seed():
    with open(SEED, encoding="utf-8") as fh:
        return json.load(fh)


def opening_from_markdown(path):
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return ""
    marker = "## 3. PRIMEIRA MENSAGEM"
    i = text.find(marker)
    if i == -1:
        return ""
    start = text.find("```", i)
    if start == -1:
        return ""
    start = text.find("\n", start) + 1
    end = text.find("```", start)
    body = text[start:end if end != -1 else len(text)].strip()
    body = body.replace("**", "")
    return body


def upsert_world(conn, data, now):
    row = conn.execute("SELECT id FROM worlds WHERE name=?", (data["name"],)).fetchone()
    if row:
        conn.execute(
            "UPDATE worlds SET description=? WHERE id=?",
            (data["description"], row["id"]),
        )
        return row["id"]
    return conn.execute(
        "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
        (data["name"], data["description"], now),
    ).lastrowid


def upsert_character(conn, world_id, data, now):
    row = conn.execute(
        "SELECT id FROM characters WHERE name=? AND world_id=?",
        (data["name"], world_id),
    ).fetchone()
    tagline = data.get("tagline", "")
    fields = {
        "kind": "npc",
        "tagline": tagline,
        "description_public": tagline,
        "persona": data.get("persona", ""),
        "greeting": data.get("greeting", ""),
        "appearance": data.get("appearance", ""),
        "personality": data.get("personality", ""),
        "backstory": data.get("backstory", ""),
        "speech_style": data.get("speech_style", ""),
        "likes": data.get("likes", ""),
        "dislikes": data.get("dislikes", ""),
        "fears": data.get("fears", ""),
        "relationship": data.get("relationship", ""),
        "secrets": data.get("secrets", ""),
        "example_dialogue": data.get("example_dialogue", ""),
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


def upsert_story(conn, world_id, data, cast_ids, cast_map, opening, narrative, now):
    row = conn.execute(
        "SELECT id FROM stories WHERE title=?", (data["title"],)
    ).fetchone()
    values = (
        world_id,
        data.get("description", ""),
        data.get("rating", "18+"),
        json.dumps(data.get("tags", []), ensure_ascii=False),
        data.get("cover", ""),
        opening,
        json.dumps(cast_ids),
        json.dumps(cast_map),
        cast_ids[0] if cast_ids else None,
        data.get("visibility", "private"),
        data.get("synopsis", ""),
        json.dumps(narrative, ensure_ascii=False),
    )
    if row:
        conn.execute(
            "UPDATE stories SET world_id=?, description=?, rating=?, tags=?,"
            " cover=?, opening=?, cast_ids=?, cast_map=?, default_character_id=?,"
            " visibility=?, synopsis=?, narrative=? WHERE id=?",
            (*values, row["id"]),
        )
        return row["id"], False
    return conn.execute(
        "INSERT INTO stories (world_id, description, rating, tags, cover,"
        " opening, cast_ids, cast_map, default_character_id, visibility,"
        " synopsis, narrative, title, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (*values, data["title"], now),
    ).lastrowid, True


def upsert_place(conn, world_id, data, now):
    row = conn.execute(
        "SELECT id FROM places WHERE name=? AND world_id=?",
        (data["name"], world_id),
    ).fetchone()
    fields = {
        "kind": data.get("kind", "ambiente"),
        "description": data.get("description", ""),
        "atmosphere": data.get("atmosphere", ""),
        "rules": data.get("rules", ""),
        "tags": json.dumps(data.get("tags", []), ensure_ascii=False),
    }
    if row:
        sets = ", ".join(f"{k}=?" for k in fields)
        conn.execute(
            f"UPDATE places SET {sets} WHERE id=?",
            (*fields.values(), row["id"]),
        )
        return row["id"], False
    cols = ", ".join(fields)
    marks = ",".join("?" for _ in fields)
    pid = conn.execute(
        f"INSERT INTO places ({cols}, world_id, name, created_at) VALUES ({marks},?,?,?)",
        (*fields.values(), world_id, data["name"], now),
    ).lastrowid
    return pid, True


def import_lore(conn, world_id, lore, now):
    added = 0
    updated = 0
    for item in lore or []:
        text = (item.get("text") or "").strip()
        if not text:
            continue
        keys = item.get("keys", "")
        row = None
        if keys:
            row = conn.execute(
                "SELECT id FROM world_facts WHERE world_id=? AND keys=?",
                (world_id, keys),
            ).fetchone()
        if row is None:
            row = conn.execute(
                "SELECT id FROM world_facts WHERE world_id=? AND text=?",
                (world_id, text),
            ).fetchone()
        if row:
            conn.execute(
                "UPDATE world_facts SET text=?, keys=? WHERE id=?",
                (text, keys, row["id"]),
            )
            updated += 1
            continue
        conn.execute(
            "INSERT INTO world_facts (world_id, text, keys, created_at) VALUES (?,?,?,?)",
            (world_id, text, keys, now),
        )
        added += 1
    return added, updated


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(HERE, "data.db"))
    ap.add_argument(
        "--opening",
        default=None,
        help="Opcional: arquivo .md de onde extrair a abertura (padrao: opening do seed).",
    )
    args = ap.parse_args()

    db.DB_PATH = args.db
    db.init()
    conn = db.connect()
    seed = load_seed()
    now = time.time()

    if args.opening:
        opening = opening_from_markdown(args.opening)
    else:
        opening = (
            seed["story"].get("opening")
            or seed["story"].get("opening_fallback", "")
        )
    opening = opening or seed["story"].get("opening_fallback", "")

    world_id = upsert_world(conn, seed["world"], now)
    ids = {}
    states = []
    for char in seed["characters"]:
        cid, created = upsert_character(conn, world_id, char, now)
        ids[char["key"]] = cid
        states.append((char["name"], cid, "novo" if created else "atualizado"))

    cast_keys = seed["story"].get("cast_keys", [])
    cast_ids = [ids[k] for k in cast_keys if k in ids]
    cast_map = {k: ids[k] for k in cast_keys if k in ids}
    narrative = seed.get("narrative", {})
    story_id, created = upsert_story(
        conn, world_id, seed["story"], cast_ids, cast_map, opening, narrative, now
    )
    lore_added, lore_updated = import_lore(
        conn, world_id, narrative.get("lore", []), now
    )
    places = []
    for place in seed.get("places", []):
        pid, pnew = upsert_place(conn, world_id, place, now)
        places.append((place["name"], pid, "novo" if pnew else "atualizado"))
    conn.commit()
    conn.close()

    print(f"banco: {args.db}")
    print(
        f"mundo #{world_id} · fatos novos: {lore_added} · fatos atualizados: "
        f"{lore_updated} · lugares: {len(places)}"
    )
    for pname, pid, pstate in places:
        print(f"lugar {pname} #{pid} ({pstate})")
    for name, cid, state in states:
        print(f"personagem {name} #{cid} ({state})")
    print(f"história #{story_id} ({'nova' if created else 'atualizada'}) · elenco {cast_map}")
    print(f"abertura: {len(opening)} caracteres")


if __name__ == "__main__":
    main()
