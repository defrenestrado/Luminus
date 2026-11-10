#!/usr/bin/env python3
"""Lista e remove dados de teste ("Mundo Teste"/"Teste") de um banco Luminus.

Por padrão só mostra o que seria removido. Use --apply para executar; nesse
caso um backup consistente (SQLite backup API) é criado antes.
"""

import argparse
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ids(conn, sql, params=()):
    return [int(row[0]) for row in conn.execute(sql, params).fetchall()]


def _placeholders(values):
    return ",".join("?" for _ in values)


def _counts(conn):
    return {
        "worlds": conn.execute("SELECT COUNT(*) FROM worlds").fetchone()[0],
        "characters": conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0],
        "sessions": conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
        "messages": conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
    }


def _backup(db_path):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = f"{db_path}.bak-clean-{stamp}"
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(backup)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return backup


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--db",
        default=os.path.join(ROOT, "server", "data.db"),
        help="banco alvo",
    )
    parser.add_argument("--world-name", default="Mundo Teste")
    parser.add_argument("--session-title", default="Teste")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"[clean] banco não encontrado: {args.db}")
        return 2

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")

    world_ids = _ids(
        conn, "SELECT id FROM worlds WHERE name=?", (args.world_name,)
    )
    char_ids = (
        _ids(
            conn,
            f"SELECT id FROM characters WHERE world_id IN ({_placeholders(world_ids)})",
            world_ids,
        )
        if world_ids
        else []
    )
    clauses = ["title=?"]
    params = [args.session_title]
    if char_ids:
        marks = _placeholders(char_ids)
        clauses.append(f"character_id IN ({marks})")
        params.extend(char_ids)
        clauses.append(f"protagonist_id IN ({marks})")
        params.extend(char_ids)
    session_ids = _ids(
        conn, f"SELECT id FROM sessions WHERE {' OR '.join(clauses)}", params
    )

    worlds = conn.execute(
        f"SELECT id, name FROM worlds WHERE id IN ({_placeholders(world_ids)})",
        world_ids,
    ).fetchall() if world_ids else []
    sessions = conn.execute(
        f"SELECT id, title FROM sessions WHERE id IN ({_placeholders(session_ids)})",
        session_ids,
    ).fetchall() if session_ids else []
    before = _counts(conn)

    print(f"[clean] banco: {args.db}")
    print(f"[clean] mundos '{args.world_name}': {len(world_ids)}")
    for row in worlds[:10]:
        print(f"  - world {row['id']}: {row['name']}")
    print(f"[clean] personagens nesses mundos: {len(char_ids)}")
    print(f"[clean] sessões a remover: {len(session_ids)}")
    for row in sessions[:10]:
        print(f"  - session {row['id']}: {row['title']}")
    print(f"[clean] antes: {before}")

    if not args.apply:
        print("\n[clean] dry-run: nada foi alterado. Use --apply para remover.")
        conn.close()
        return 0

    if not (world_ids or session_ids):
        print("[clean] nada a remover.")
        conn.close()
        return 0

    backup = _backup(args.db)
    print(f"[clean] backup: {backup}")

    try:
        conn.execute("BEGIN")
        if session_ids:
            conn.execute(
                f"DELETE FROM sessions WHERE id IN ({_placeholders(session_ids)})",
                session_ids,
            )
        if char_ids:
            conn.execute(
                f"DELETE FROM characters WHERE id IN ({_placeholders(char_ids)})",
                char_ids,
            )
        if world_ids:
            conn.execute(
                f"DELETE FROM worlds WHERE id IN ({_placeholders(world_ids)})",
                world_ids,
            )
        conn.commit()
    except Exception:
        conn.rollback()
        conn.close()
        raise

    after = _counts(conn)
    print(f"[clean] depois: {after}")
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
