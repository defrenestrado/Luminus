"""Sincronizacao PC <-> celular do Luminus.

Formato "luminus-sync-pack": mundos, lugares, fatos, personagens, historias,
sessoes (mensagens, estados, elenco, capitulos, threads, fatos, vozes) e a
lista de imagens referenciadas (/art/...).

Cada entidade sincronizada tem um `sync_id` (UUID) estavel entre aparelhos.
- PC -> celular: exporta o pacote e o celular baixa as imagens que faltam.
- celular -> PC: envia o pacote; sessoes novas entram; sessoes que avancaram
  so no celular fazem fast-forward; se os dois lados avancaram desde o ultimo
  ponto comum, o PC cria uma ramificacao (branch) e devolve o `rekey` para o
  celular apontar a sessao local para o novo sync_id.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Dict, Iterable, List, Optional

import db

SYNC_FORMAT = "luminus-sync-pack"
SYNC_VERSION = 1

_SYNCED_TABLES = (
    "worlds",
    "places",
    "characters",
    "stories",
    "sessions",
    "messages",
)

_MEDIA_RE = re.compile(r"/art/[A-Za-z0-9][A-Za-z0-9._%\-/]*")


def new_sync_id() -> str:
    return uuid.uuid4().hex


def ensure_schema(conn) -> None:
    for table in _SYNCED_TABLES:
        db._ensure_column(conn, table, "sync_id", "TEXT NOT NULL DEFAULT ''")
        conn.execute(
            f"CREATE INDEX IF NOT EXISTS idx_{table}_sync ON {table}(sync_id)"
        )
    conn.commit()


def _ensure_ids(conn, table: str) -> None:
    rows = conn.execute(
        f"SELECT id FROM {table} WHERE sync_id IS NULL OR sync_id=''"
    ).fetchall()
    if not rows:
        return
    for row in rows:
        conn.execute(
            f"UPDATE {table} SET sync_id=? WHERE id=?",
            (new_sync_id(), row[0]),
        )
    conn.commit()


def _rows(conn, sql: str, params: Iterable[Any] = ()) -> List[Dict[str, Any]]:
    return [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]


def _table_columns(conn, table: str) -> List[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def _insert(conn, table: str, data: Dict[str, Any]) -> int:
    cols = _table_columns(conn, table)
    keys = [k for k in data if k in cols]
    if not keys:
        raise ValueError(f"nada para inserir em {table}")
    sql = (
        f"INSERT INTO {table} ({','.join(keys)}) "
        f"VALUES ({','.join('?' for _ in keys)})"
    )
    cur = conn.execute(sql, tuple(data[k] for k in keys))
    return int(cur.lastrowid)


def _update(conn, table: str, row_id: int, data: Dict[str, Any]) -> None:
    cols = set(_table_columns(conn, table))
    keys = [k for k in data if k in cols and k not in ("id",)]
    if not keys:
        return
    sql = f"UPDATE {table} SET {','.join(k + '=?' for k in keys)} WHERE id=?"
    conn.execute(sql, tuple(data[k] for k in keys) + (row_id,))


def _loads(raw, default):
    try:
        val = json.loads(raw or "")
        return val if isinstance(val, type(default)) else default
    except (ValueError, TypeError):
        return default


# ---------------------------------------------------------------------------
# Exportacao
# ---------------------------------------------------------------------------


def export_pack(conn, art_dir: Optional[str] = None) -> Dict[str, Any]:
    ensure_schema(conn)
    for table in _SYNCED_TABLES:
        _ensure_ids(conn, table)

    worlds = _rows(conn, "SELECT * FROM worlds ORDER BY id")
    places = _rows(conn, "SELECT * FROM places ORDER BY id")
    facts = _rows(conn, "SELECT * FROM world_facts ORDER BY id")
    characters = _rows(conn, "SELECT * FROM characters ORDER BY id")
    stories = _rows(conn, "SELECT * FROM stories ORDER BY id")
    sessions = _rows(conn, "SELECT * FROM sessions ORDER BY id")
    messages_all = _rows(conn, "SELECT * FROM messages ORDER BY id")
    states_all = _rows(conn, "SELECT * FROM message_states ORDER BY message_id")
    cast_all = _rows(conn, "SELECT * FROM session_cast ORDER BY position")
    chapters_all = _rows(conn, "SELECT * FROM chapters ORDER BY id")
    threads_all = _rows(conn, "SELECT * FROM threads ORDER BY id")
    efacts_all = _rows(conn, "SELECT * FROM entity_facts ORDER BY id")
    voices_all = _rows(conn, "SELECT * FROM world_voices ORDER BY id")

    world_sync = {w["id"]: w["sync_id"] for w in worlds}
    place_sync = {p["id"]: p["sync_id"] for p in places}
    char_sync = {c["id"]: c["sync_id"] for c in characters}
    story_sync = {s["id"]: s["sync_id"] for s in stories}
    session_sync = {s["id"]: s["sync_id"] for s in sessions}
    msg_sync = {m["id"]: m["sync_id"] for m in messages_all}

    out_worlds = [
        {
            "sync_id": w["sync_id"],
            "name": w["name"],
            "description": w.get("description") or "",
            "created_at": w.get("created_at") or time.time(),
        }
        for w in worlds
    ]

    out_places = [
        {
            "sync_id": p["sync_id"],
            "world_sync_id": world_sync.get(p.get("world_id")),
            "name": p["name"],
            "kind": p.get("kind") or "ambiente",
            "description": p.get("description") or "",
            "atmosphere": p.get("atmosphere") or "",
            "rules": p.get("rules") or "",
            "tags": p.get("tags") or "[]",
            "created_at": p.get("created_at") or time.time(),
        }
        for p in places
    ]

    out_facts = [
        {
            "world_sync_id": world_sync.get(f.get("world_id")),
            "text": f.get("text") or "",
            "keys": f.get("keys") or "",
            "created_at": f.get("created_at") or time.time(),
        }
        for f in facts
        if world_sync.get(f.get("world_id"))
    ]

    out_chars = []
    for c in characters:
        data = {
            k: v
            for k, v in c.items()
            if k not in ("id", "world_id")
        }
        data["world_sync_id"] = world_sync.get(c.get("world_id"))
        out_chars.append(data)

    out_stories = []
    for s in stories:
        data = {
            k: v
            for k, v in s.items()
            if k
            not in (
                "id",
                "world_id",
                "cast_ids",
                "cast_map",
                "default_character_id",
            )
        }
        data["world_sync_id"] = world_sync.get(s.get("world_id"))
        cast_ids = _loads(s.get("cast_ids"), [])
        data["cast_sync_ids"] = [
            char_sync.get(int(cid))
            for cid in cast_ids
            if isinstance(cid, (int, str))
            and str(cid).lstrip("-").isdigit()
            and char_sync.get(int(cid))
        ]
        cast_map = _loads(s.get("cast_map"), {})
        data["cast_map_sync"] = {
            str(name): char_sync.get(int(cid))
            for name, cid in cast_map.items()
            if str(cid).lstrip("-").isdigit()
            and char_sync.get(int(cid))
        }
        dc = s.get("default_character_id")
        data["default_character_sync_id"] = (
            char_sync.get(int(dc)) if dc else None
        )
        out_stories.append(data)

    msgs_by_session: Dict[int, List[Dict[str, Any]]] = {}
    for m in messages_all:
        msgs_by_session.setdefault(m["session_id"], []).append(m)
    states_by_session: Dict[int, List[Dict[str, Any]]] = {}
    for st in states_all:
        states_by_session.setdefault(st["session_id"], []).append(st)
    cast_by_session: Dict[int, List[Dict[str, Any]]] = {}
    for c in cast_all:
        cast_by_session.setdefault(c["session_id"], []).append(c)
    chapters_by_session: Dict[int, List[Dict[str, Any]]] = {}
    for c in chapters_all:
        chapters_by_session.setdefault(c["session_id"], []).append(c)
    threads_by_session: Dict[int, List[Dict[str, Any]]] = {}
    for t in threads_all:
        threads_by_session.setdefault(t["session_id"], []).append(t)
    efacts_by_session: Dict[int, List[Dict[str, Any]]] = {}
    for e in efacts_all:
        efacts_by_session.setdefault(e["session_id"], []).append(e)
    voices_by_session: Dict[int, List[Dict[str, Any]]] = {}
    for v in voices_all:
        if v.get("session_id"):
            voices_by_session.setdefault(v["session_id"], []).append(v)

    out_sessions = []
    for s in sessions:
        sid = s["id"]
        msgs = msgs_by_session.get(sid, [])
        local_msg_sync = {m["id"]: m["sync_id"] for m in msgs}
        data = {
            k: v
            for k, v in s.items()
            if k
            not in (
                "id",
                "character_id",
                "protagonist_id",
                "place_id",
                "story_id",
                "parent_id",
                "branch_from",
            )
        }
        data["character_sync_id"] = char_sync.get(s.get("character_id"))
        data["protagonist_sync_id"] = char_sync.get(s.get("protagonist_id"))
        data["place_sync_id"] = place_sync.get(s.get("place_id"))
        data["story_sync_id"] = story_sync.get(s.get("story_id"))
        data["parent_sync_id"] = session_sync.get(s.get("parent_id"))
        data["branch_from_sync_id"] = local_msg_sync.get(s.get("branch_from"))
        out_sessions.append(
            {
                "session": data,
                "messages": [
                    {
                        "sync_id": m["sync_id"],
                        "role": m["role"],
                        "content": m["content"],
                        "created_at": m["created_at"],
                    }
                    for m in msgs
                ],
                "message_states": [
                    {
                        "message_sync_id": local_msg_sync.get(st["message_id"]),
                        "state": st.get("state") or "{}",
                        "created_at": st.get("created_at") or time.time(),
                    }
                    for st in states_by_session.get(sid, [])
                    if local_msg_sync.get(st["message_id"])
                ],
                "cast": [
                    {
                        "character_sync_id": char_sync.get(c["character_id"]),
                        "position": c.get("position") or 0,
                        "created_at": c.get("created_at") or time.time(),
                    }
                    for c in cast_by_session.get(sid, [])
                    if char_sync.get(c["character_id"])
                ],
                "chapters": [
                    {
                        "number": c.get("number") or 0,
                        "summary": c.get("summary") or "",
                        "start_sync_id": local_msg_sync.get(c.get("start_id")),
                        "end_sync_id": local_msg_sync.get(c.get("end_id")),
                        "created_at": c.get("created_at") or time.time(),
                    }
                    for c in chapters_by_session.get(sid, [])
                ],
                "threads": [
                    {
                        k: v
                        for k, v in t.items()
                        if k not in ("id", "session_id")
                    }
                    for t in threads_by_session.get(sid, [])
                ],
                "entity_facts": [
                    {
                        "entity": e.get("entity") or "",
                        "fact": e.get("fact") or "",
                        "known_by": e.get("known_by") or "[]",
                        "source_turn": e.get("source_turn") or 0,
                        "created_at": e.get("created_at") or time.time(),
                    }
                    for e in efacts_by_session.get(sid, [])
                ],
                "voices": [
                    {
                        k: v
                        for k, v in vo.items()
                        if k not in ("id", "session_id", "world_id")
                    }
                    | {"world_sync_id": world_sync.get(vo.get("world_id"))}
                    for vo in voices_by_session.get(sid, [])
                ],
            }
        )

    out_world_voices = [
        {
            k: v
            for k, v in vo.items()
            if k not in ("id", "session_id", "world_id")
        }
        | {"world_sync_id": world_sync.get(vo.get("world_id"))}
        for vo in voices_all
        if not vo.get("session_id")
    ]

    pack: Dict[str, Any] = {
        "format": SYNC_FORMAT,
        "version": SYNC_VERSION,
        "exported_at": time.time(),
        "worlds": out_worlds,
        "places": out_places,
        "world_facts": out_facts,
        "characters": out_chars,
        "stories": out_stories,
        "sessions": out_sessions,
        "world_voices": out_world_voices,
    }

    media = set()
    try:
        blob = json.dumps(
            {k: v for k, v in pack.items() if k != "media"},
            ensure_ascii=False,
        )
        for match in _MEDIA_RE.findall(blob):
            rel = urllib.parse.unquote(match[len("/art/"):])
            if not rel or rel.startswith(".") or ".." in rel.split("/"):
                continue
            if art_dir:
                full = os.path.abspath(os.path.join(art_dir, rel))
                if full.startswith(os.path.abspath(art_dir) + os.sep) and os.path.isfile(full):
                    media.add(match)
            else:
                media.add(match)
    except Exception:  # noqa: BLE001
        media = set()
    pack["media"] = sorted(media)
    pack["counts"] = {
        "worlds": len(out_worlds),
        "characters": len(out_chars),
        "stories": len(out_stories),
        "sessions": len(out_sessions),
        "messages": sum(len(b["messages"]) for b in out_sessions),
        "media": len(pack["media"]),
    }
    return pack


# ---------------------------------------------------------------------------
# Importacao / merge
# ---------------------------------------------------------------------------


def _map_world(conn, item: Dict[str, Any], stats: Dict[str, Any]) -> Optional[int]:
    sync_id = str(item.get("sync_id") or "").strip() or new_sync_id()
    row = conn.execute(
        "SELECT id FROM worlds WHERE sync_id=?", (sync_id,)
    ).fetchone()
    if row:
        return int(row["id"])
    nid = _insert(
        conn,
        "worlds",
        {
            "sync_id": sync_id,
            "name": item.get("name") or "Mundo",
            "description": item.get("description") or "",
            "created_at": item.get("created_at") or time.time(),
        },
    )
    stats["worlds"] += 1
    return nid


def _map_place(conn, item, world_map, stats) -> Optional[int]:
    sync_id = str(item.get("sync_id") or "").strip() or new_sync_id()
    row = conn.execute(
        "SELECT id FROM places WHERE sync_id=?", (sync_id,)
    ).fetchone()
    if row:
        return int(row["id"])
    wid = world_map.get(item.get("world_sync_id"))
    nid = _insert(
        conn,
        "places",
        {
            "sync_id": sync_id,
            "world_id": wid,
            "name": item.get("name") or "Lugar",
            "kind": item.get("kind") or "ambiente",
            "description": item.get("description") or "",
            "atmosphere": item.get("atmosphere") or "",
            "rules": item.get("rules") or "",
            "tags": item.get("tags") or "[]",
            "created_at": item.get("created_at") or time.time(),
        },
    )
    stats["places"] += 1
    return nid


def _map_character(conn, item, world_map, stats) -> Optional[int]:
    sync_id = str(item.get("sync_id") or "").strip() or new_sync_id()
    row = conn.execute(
        "SELECT id FROM characters WHERE sync_id=?", (sync_id,)
    ).fetchone()
    if row:
        return int(row["id"])
    data = {
        k: v
        for k, v in item.items()
        if k not in ("id", "world_sync_id")
    }
    data["sync_id"] = sync_id
    data["world_id"] = world_map.get(item.get("world_sync_id"))
    data.setdefault("created_at", time.time())
    data.setdefault("kind", "npc")
    data.setdefault("name", "Sem nome")
    nid = _insert(conn, "characters", data)
    stats["characters"] += 1
    return nid


def _map_story(conn, item, world_map, char_map, stats) -> Optional[int]:
    sync_id = str(item.get("sync_id") or "").strip() or new_sync_id()
    row = conn.execute(
        "SELECT id FROM stories WHERE sync_id=?", (sync_id,)
    ).fetchone()
    if row:
        return int(row["id"])
    data = {
        k: v
        for k, v in item.items()
        if k
        not in (
            "world_sync_id",
            "cast_sync_ids",
            "cast_map_sync",
            "default_character_sync_id",
        )
    }
    data["sync_id"] = sync_id
    data["world_id"] = world_map.get(item.get("world_sync_id"))
    cast_ids = [
        char_map[cid]
        for cid in (item.get("cast_sync_ids") or [])
        if cid in char_map
    ]
    data["cast_ids"] = json.dumps(cast_ids)
    cast_map = {}
    for name, cid in (item.get("cast_map_sync") or {}).items():
        if cid in char_map:
            cast_map[str(name)] = char_map[cid]
    data["cast_map"] = json.dumps(cast_map, ensure_ascii=False)
    dc = item.get("default_character_sync_id")
    data["default_character_id"] = char_map.get(dc) if dc else None
    data.setdefault("created_at", time.time())
    data.setdefault("title", "Historia")
    nid = _insert(conn, "stories", data)
    stats["stories"] += 1
    return nid


_SESSION_FIELDS = (
    "title",
    "summary",
    "summarized_until",
    "turn_count",
    "opening_generated",
    "scene_image",
    "scene_prompt",
    "scene_video",
    "ledger",
    "recap",
    "archived",
    "chapters_summary",
    "updated_at",
)


def _insert_bundle(
    conn,
    bundle: Dict[str, Any],
    maps: Dict[str, Dict[str, int]],
    *,
    sync_id: str,
    parent_id: Optional[int] = None,
    branch_from: Optional[int] = None,
    title: Optional[str] = None,
    stats: Dict[str, Any],
) -> Optional[int]:
    s = dict(bundle.get("session") or {})
    char_id = maps["characters"].get(s.get("character_sync_id"))
    if char_id is None:
        stats.setdefault("skipped_sessions", []).append(
            s.get("sync_id") or "?"
        )
        return None
    data = {k: s.get(k) for k in _SESSION_FIELDS if k in s}
    data.update(
        {
            "sync_id": sync_id,
            "character_id": char_id,
            "protagonist_id": maps["characters"].get(
                s.get("protagonist_sync_id")
            ),
            "story_id": maps["stories"].get(s.get("story_sync_id")),
            "place_id": maps["places"].get(s.get("place_sync_id")),
            "parent_id": parent_id
            if parent_id is not None
            else maps["sessions"].get(s.get("parent_sync_id")),
            "title": title if title is not None else (s.get("title") or ""),
            "created_at": s.get("created_at") or time.time(),
            "updated_at": s.get("updated_at") or time.time(),
        }
    )
    sid = _insert(conn, "sessions", data)
    stats["sessions"] += 1
    msg_map: Dict[str, int] = {}
    for m in bundle.get("messages") or []:
        msid = str(m.get("sync_id") or "").strip() or new_sync_id()
        mid = _insert(
            conn,
            "messages",
            {
                "session_id": sid,
                "role": m.get("role") or "assistant",
                "content": m.get("content") or "",
                "created_at": m.get("created_at") or time.time(),
                "sync_id": msid,
            },
        )
        msg_map[msid] = mid
        stats["messages"] += 1
    if branch_from is None and s.get("branch_from_sync_id"):
        branch_from = msg_map.get(s.get("branch_from_sync_id"))
    if branch_from is not None:
        conn.execute(
            "UPDATE sessions SET branch_from=? WHERE id=?", (branch_from, sid)
        )
    _replace_children(conn, sid, bundle, msg_map, maps["characters"])
    return sid


def _replace_children(
    conn,
    sid: int,
    bundle: Dict[str, Any],
    msg_map: Dict[str, int],
    char_map: Dict[str, int],
) -> None:
    conn.execute("DELETE FROM session_cast WHERE session_id=?", (sid,))
    for c in bundle.get("cast") or []:
        cid = char_map.get(c.get("character_sync_id"))
        if cid is None:
            continue
        conn.execute(
            "INSERT OR IGNORE INTO session_cast "
            "(session_id, character_id, position, created_at) VALUES (?,?,?,?)",
            (sid, cid, int(c.get("position") or 0), c.get("created_at") or time.time()),
        )

    conn.execute("DELETE FROM message_states WHERE session_id=?", (sid,))
    for st in bundle.get("message_states") or []:
        mid = msg_map.get(st.get("message_sync_id"))
        if mid is None:
            continue
        conn.execute(
            "INSERT OR REPLACE INTO message_states "
            "(message_id, session_id, state, created_at) VALUES (?,?,?,?)",
            (mid, sid, st.get("state") or "{}", st.get("created_at") or time.time()),
        )

    conn.execute("DELETE FROM chapters WHERE session_id=?", (sid,))
    for ch in bundle.get("chapters") or []:
        start_id = msg_map.get(ch.get("start_sync_id"))
        end_id = msg_map.get(ch.get("end_sync_id"))
        if start_id is None or end_id is None:
            continue
        _insert(
            conn,
            "chapters",
            {
                "session_id": sid,
                "number": int(ch.get("number") or 0),
                "summary": ch.get("summary") or "",
                "start_id": start_id,
                "end_id": end_id,
                "created_at": ch.get("created_at") or time.time(),
            },
        )

    conn.execute("DELETE FROM threads WHERE session_id=?", (sid,))
    for t in bundle.get("threads") or []:
        data = {
            k: v
            for k, v in t.items()
            if k not in ("id", "session_id")
        }
        data["session_id"] = sid
        data.setdefault("title", "")
        data.setdefault("created_at", time.time())
        data.setdefault("updated_at", data["created_at"])
        _insert(conn, "threads", data)

    conn.execute("DELETE FROM entity_facts WHERE session_id=?", (sid,))
    for ef in bundle.get("entity_facts") or []:
        try:
            _insert(
                conn,
                "entity_facts",
                {
                    "session_id": sid,
                    "entity": ef.get("entity") or "",
                    "fact": ef.get("fact") or "",
                    "known_by": ef.get("known_by") or "[]",
                    "source_turn": int(ef.get("source_turn") or 0),
                    "created_at": ef.get("created_at") or time.time(),
                },
            )
        except Exception:  # noqa: BLE001 - fato duplicado
            pass

    conn.execute("DELETE FROM world_voices WHERE session_id=?", (sid,))
    for vo in bundle.get("voices") or []:
        data = {
            k: v
            for k, v in vo.items()
            if k not in ("id", "session_id", "world_id", "world_sync_id")
        }
        data["session_id"] = sid
        data["world_id"] = None
        data.setdefault("created_at", time.time())
        _insert(conn, "world_voices", data)


def import_pack(
    conn,
    pack: Dict[str, Any],
    *,
    origin: str = "phone",
    on_conflict: str = "branch",
) -> Dict[str, Any]:
    if not isinstance(pack, dict) or pack.get("format") != SYNC_FORMAT:
        raise ValueError("formato de sync pack invalido")
    if int(pack.get("version") or 0) > SYNC_VERSION:
        raise ValueError(f"sync pack versao {pack.get('version')} nao suportada")
    ensure_schema(conn)
    stats: Dict[str, Any] = {
        "worlds": 0,
        "places": 0,
        "characters": 0,
        "stories": 0,
        "sessions": 0,
        "messages": 0,
        "updated_sessions": [],
        "branches": [],
        "conflicts_skipped": [],
        "rekey": {},
    }
    world_map: Dict[str, int] = {}
    for item in pack.get("worlds") or []:
        wid = _map_world(conn, item, stats)
        if wid and item.get("sync_id"):
            world_map[item["sync_id"]] = wid

    place_map: Dict[str, int] = {}
    for item in pack.get("places") or []:
        pid = _map_place(conn, item, world_map, stats)
        if pid and item.get("sync_id"):
            place_map[item["sync_id"]] = pid

    for fact in pack.get("world_facts") or []:
        wid = world_map.get(fact.get("world_sync_id"))
        if not wid:
            continue
        exists = conn.execute(
            "SELECT id FROM world_facts WHERE world_id=? AND text=?",
            (wid, fact.get("text") or ""),
        ).fetchone()
        if not exists:
            _insert(
                conn,
                "world_facts",
                {
                    "world_id": wid,
                    "text": fact.get("text") or "",
                    "keys": fact.get("keys") or "",
                    "created_at": fact.get("created_at") or time.time(),
                },
            )

    char_map: Dict[str, int] = {}
    for item in pack.get("characters") or []:
        cid = _map_character(conn, item, world_map, stats)
        if cid and item.get("sync_id"):
            char_map[item["sync_id"]] = cid

    story_map: Dict[str, int] = {}
    for item in pack.get("stories") or []:
        sid = _map_story(conn, item, world_map, char_map, stats)
        if sid and item.get("sync_id"):
            story_map[item["sync_id"]] = sid

    # Vozes de mundo (sem sessao).
    for vo in pack.get("world_voices") or []:
        wid = world_map.get(vo.get("world_sync_id"))
        data = {
            k: v
            for k, v in vo.items()
            if k not in ("world_sync_id",)
        }
        data["world_id"] = wid
        data["session_id"] = None
        data.setdefault("created_at", time.time())
        exists = conn.execute(
            "SELECT id FROM world_voices WHERE world_id IS ? AND title=? "
            "AND body=? AND source=?",
            (wid, data.get("title") or "", data.get("body") or "", data.get("source") or ""),
        ).fetchone()
        if not exists:
            _insert(conn, "world_voices", data)

    session_map: Dict[str, int] = {}
    # Sessoes existentes indexadas por sync_id.
    existing_by_sync: Dict[str, Dict[str, Any]] = {}
    for row in _rows(conn, "SELECT * FROM sessions ORDER BY id"):
        if row.get("sync_id"):
            existing_by_sync[row["sync_id"]] = row

    maps = {
        "worlds": world_map,
        "places": place_map,
        "characters": char_map,
        "stories": story_map,
        "sessions": session_map,
    }

    for bundle in pack.get("sessions") or []:
        s = dict(bundle.get("session") or {})
        incoming_sync = str(s.get("sync_id") or "").strip() or new_sync_id()
        incoming_msgs = []
        for m in bundle.get("messages") or []:
            incoming_msgs.append(
                {
                    **m,
                    "sync_id": str(m.get("sync_id") or "").strip()
                    or new_sync_id(),
                }
            )
        bundle = dict(bundle)
        bundle["messages"] = incoming_msgs

        existing = existing_by_sync.get(incoming_sync)
        if existing is None:
            sid = _insert_bundle(
                conn,
                bundle,
                maps,
                sync_id=incoming_sync,
                stats=stats,
            )
            if sid:
                existing_by_sync[incoming_sync] = dict(
                    conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
                )
                session_map[incoming_sync] = sid
            continue

        local_sid = int(existing["id"])
        session_map[incoming_sync] = local_sid
        local_rows = _rows(
            conn,
            "SELECT id, sync_id FROM messages WHERE session_id=? ORDER BY id",
            (local_sid,),
        )
        if any(not r["sync_id"] for r in local_rows):
            for r in local_rows:
                if not r["sync_id"]:
                    conn.execute(
                        "UPDATE messages SET sync_id=? WHERE id=?",
                        (new_sync_id(), r["id"]),
                    )
            local_rows = _rows(
                conn,
                "SELECT id, sync_id FROM messages WHERE session_id=? ORDER BY id",
                (local_sid,),
            )
        local_ids = [r["sync_id"] for r in local_rows]
        incoming_ids = [m["sync_id"] for m in incoming_msgs]
        common = 0
        while (
            common < len(local_ids)
            and common < len(incoming_ids)
            and local_ids[common] == incoming_ids[common]
        ):
            common += 1

        if common == len(incoming_ids):
            # Nada novo no celular; no maximo metadados mais recentes.
            if (
                float(s.get("updated_at") or 0) > float(existing.get("updated_at") or 0)
                and common == len(local_ids)
            ):
                upd = {k: s.get(k) for k in _SESSION_FIELDS if k in s}
                upd["sync_id"] = incoming_sync
                _update(conn, "sessions", local_sid, upd)
                stats["updated_sessions"].append(local_sid)
            continue

        if common == len(local_ids):
            # Fast-forward: PC parado no mesmo ponto, celular avancou.
            msg_map = {r["sync_id"]: int(r["id"]) for r in local_rows}
            for m in incoming_msgs[common:]:
                mid = _insert(
                    conn,
                    "messages",
                    {
                        "session_id": local_sid,
                        "role": m.get("role") or "assistant",
                        "content": m.get("content") or "",
                        "created_at": m.get("created_at") or time.time(),
                        "sync_id": m["sync_id"],
                    },
                )
                msg_map[m["sync_id"]] = mid
                stats["messages"] += 1
            upd = {k: s.get(k) for k in _SESSION_FIELDS if k in s}
            upd["sync_id"] = incoming_sync
            _update(conn, "sessions", local_sid, upd)
            _replace_children(conn, local_sid, bundle, msg_map, char_map)
            stats["updated_sessions"].append(local_sid)
            continue

        # Divergiu (os dois avancaram ou historico diferente).
        if on_conflict == "skip":
            stats["conflicts_skipped"].append(
                {
                    "session_id": local_sid,
                    "sync_id": incoming_sync,
                    "title": existing.get("title") or "",
                    "local_messages": len(local_ids),
                    "incoming_messages": len(incoming_ids),
                }
            )
            continue

        new_sync = new_sync_id()
        base_title = s.get("title") or existing.get("title") or "Sessao"
        suffix = " (ramificacao do celular)" if origin == "phone" else " (ramificacao)"
        branch_parent_msg = (
            int(local_rows[common - 1]["id"]) if common > 0 else None
        )
        new_sid = _insert_bundle(
            conn,
            bundle,
            maps,
            sync_id=new_sync,
            parent_id=local_sid,
            branch_from=branch_parent_msg,
            title=f"{base_title}{suffix}",
            stats=stats,
        )
        stats["branches"].append(
            {
                "local_session_id": local_sid,
                "new_session_id": new_sid,
                "sync_id": incoming_sync,
                "new_sync_id": new_sync,
                "title": f"{base_title}{suffix}",
                "common_messages": common,
            }
        )
        stats["rekey"][incoming_sync] = new_sync
        if new_sid:
            session_map[new_sync] = new_sid

    conn.commit()
    return stats


# ---------------------------------------------------------------------------
# HTTP entre aparelhos
# ---------------------------------------------------------------------------


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: Optional[dict] = None,
    admin_key: str = "",
    timeout: float = 120.0,
) -> dict:
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if admin_key:
        headers["x-admin-key"] = admin_key
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {exc.code}: {body[:300]}") from exc


def download_media(
    pc_url: str,
    media: Iterable[str],
    art_dir: str,
    *,
    admin_key: str = "",
    timeout: float = 20.0,
) -> Dict[str, int]:
    base = pc_url.rstrip("/")
    os.makedirs(art_dir, exist_ok=True)
    art_abs = os.path.abspath(art_dir)
    downloaded = 0
    skipped = 0
    failed = 0
    for path in media or []:
        if not isinstance(path, str) or not path.startswith("/art/"):
            continue
        rel = urllib.parse.unquote(path[len("/art/"):])
        if not rel or rel.startswith(".") or ".." in rel.split("/"):
            continue
        full = os.path.abspath(os.path.join(art_abs, rel))
        if not full.startswith(art_abs + os.sep):
            continue
        if os.path.isfile(full) and os.path.getsize(full) > 0:
            skipped += 1
            continue
        os.makedirs(os.path.dirname(full), exist_ok=True)
        url = f"{base}/art/{urllib.parse.quote(rel)}"
        headers = {"Accept": "*/*"}
        if admin_key:
            headers["x-admin-key"] = admin_key
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    failed += 1
                    continue
                with open(full, "wb") as fh:
                    while True:
                        chunk = resp.read(64 * 1024)
                        if not chunk:
                            break
                        fh.write(chunk)
            downloaded += 1
        except Exception:  # noqa: BLE001
            failed += 1
    return {
        "downloaded": downloaded,
        "skipped": skipped,
        "failed": failed,
        "total": downloaded + skipped + failed,
    }


def pull_from_pc(
    pc_url: str,
    admin_key: str,
    art_dir: str,
) -> Dict[str, Any]:
    pack = _http_json(
        f"{pc_url.rstrip('/')}/api/sync/export",
        admin_key=admin_key,
        timeout=180.0,
    )
    conn = db.connect()
    try:
        res = import_pack(conn, pack, origin="pc", on_conflict="skip")
    finally:
        conn.close()
    media_stats = download_media(
        pc_url, pack.get("media") or [], art_dir, admin_key=admin_key
    )
    res["media"] = media_stats
    res["pack_counts"] = pack.get("counts") or {}
    return res


def push_to_pc(
    pc_url: str,
    admin_key: str,
    art_dir: Optional[str] = None,
) -> Dict[str, Any]:
    conn = db.connect()
    try:
        pack = export_pack(conn, art_dir=art_dir)
    finally:
        conn.close()
    res = _http_json(
        f"{pc_url.rstrip('/')}/api/sync/push",
        method="POST",
        payload=pack,
        admin_key=admin_key,
        timeout=240.0,
    )
    rekey = res.get("rekey") or {}
    if rekey:
        conn = db.connect()
        try:
            ensure_schema(conn)
            for old, new in rekey.items():
                conn.execute(
                    "UPDATE sessions SET sync_id=? WHERE sync_id=?", (new, old)
                )
            conn.commit()
        finally:
            conn.close()
    res["pushed"] = pack.get("counts") or {}
    return res


def status(conn) -> Dict[str, Any]:
    ensure_schema(conn)
    out = {}
    for table in _SYNCED_TABLES:
        out[table] = int(
            conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
        )
    return {"ok": True, "format": SYNC_FORMAT, "counts": out}
