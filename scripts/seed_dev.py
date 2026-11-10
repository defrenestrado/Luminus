#!/usr/bin/env python3
"""Cria um banco de desenvolvimento jogável (`server/data.dev.db`).

Idempotente: reaproveita mundo/personagens/sessão se já existirem.
"""

import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))

import db  # noqa: E402


def _one(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--db",
        default=os.path.join(ROOT, "server", "data.dev.db"),
        help="caminho do banco de desenvolvimento",
    )
    parser.add_argument("--world", default="Nadir")
    parser.add_argument("--npc", default="Keiko")
    parser.add_argument("--protagonist", default="Ren")
    args = parser.parse_args()

    db.DB_PATH = args.db
    db.init()
    conn = db.connect()
    now = time.time()

    world = _one(conn, "SELECT * FROM worlds WHERE name=?", (args.world,))
    if not world:
        cur = conn.execute(
            "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
            (
                args.world,
                "Cidade portuária de néon e dívidas antigas. Cenário do "
                "vertical slice de desenvolvimento.",
                now,
            ),
        )
        world_id = int(cur.lastrowid)
        print(f"[seed] mundo criado: {args.world} (id {world_id})")
    else:
        world_id = int(world["id"])
        print(f"[seed] mundo existente: {args.world} (id {world_id})")

    npc = _one(
        conn,
        "SELECT * FROM characters WHERE kind='npc' AND name=? AND world_id=?",
        (args.npc, world_id),
    )
    if not npc:
        cur = conn.execute(
            "INSERT INTO characters (kind, name, tagline, description_public,"
            " personality, appearance, speech_style, likes, dislikes, fears,"
            " tags, world_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "npc",
                args.npc,
                "Sorriso controlado, memória longa",
                "Anfitriã de um salão onde todo contrato tem duas versões.",
                "Composta, econômica nas palavras, testa antes de confiar.",
                "Cabelo escuro preso, casaco cinza, luvas finas.",
                "Baixa, pausada, nunca levanta a voz.",
                "chá frio; contratos bem escritos",
                "pressa; quem fala demais",
                "perder a irmã para a mesma dívida",
                "anfitriã, contrato, aurora",
                world_id,
                now,
            ),
        )
        npc_id = int(cur.lastrowid)
        print(f"[seed] NPC criado: {args.npc} (id {npc_id})")
    else:
        npc_id = int(npc["id"])
        print(f"[seed] NPC existente: {args.npc} (id {npc_id})")

    hero = _one(
        conn,
        "SELECT * FROM characters WHERE kind='protagonist' AND name=?"
        " AND world_id=?",
        (args.protagonist, world_id),
    )
    if not hero:
        attributes = json.dumps(
            {"corpo": 10, "mente": 12, "presenca": 11, "sorte": 10}
        )
        skills = json.dumps(
            {
                "luta": 0,
                "atletismo": 1,
                "vigor": 1,
                "furtividade": 2,
                "investigacao": 2,
                "persuasao": 2,
            }
        )
        cur = conn.execute(
            "INSERT INTO characters (kind, name, tagline, description_public,"
            " personality, appearance, attributes, skills, world_id,"
            " created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                "protagonist",
                args.protagonist,
                "Forasteiro com uma dívida e um nome falso",
                "Você interpreta Ren, recém-chegado a Nadir.",
                "Desconfiado, curioso, aprende rápido.",
                "Cabelo curto, casaco gasto, olhar atento.",
                attributes,
                skills,
                world_id,
                now,
            ),
        )
        hero_id = int(cur.lastrowid)
        print(f"[seed] protagonista criado: {args.protagonist} (id {hero_id})")
    else:
        hero_id = int(hero["id"])
        print(f"[seed] protagonista existente: {args.protagonist} (id {hero_id})")

    session = _one(
        conn,
        "SELECT * FROM sessions WHERE character_id=? AND protagonist_id=?",
        (npc_id, hero_id),
    )
    if not session:
        cur = conn.execute(
            "INSERT INTO sessions (character_id, protagonist_id, title,"
            " created_at, updated_at) VALUES (?,?,?,?,?)",
            (npc_id, hero_id, f"{args.world}: {args.npc}", now, now),
        )
        session_id = int(cur.lastrowid)
        print(f"[seed] sessão criada (id {session_id})")
    else:
        session_id = int(session["id"])
        print(f"[seed] sessão existente (id {session_id})")

    conn.commit()
    conn.close()
    print(
        "\nPronto. Para subir o servidor de dev:\n"
        f"  LUMINUS_DB={args.db} LUMINUS_API_PORT=5113 "
        "LUMINUS_DISCOVERY_PORT=5114 \\\n"
        "    server/.venv/bin/uvicorn main:app --app-dir server --host 127.0.0.1 --port 5113"
    )
    print(
        "No app, aponte o servidor para http://127.0.0.1:5113 "
        f"e abra a sessão {session_id}."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
