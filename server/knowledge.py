"""Memoria em grafo (Remember Me): extrai fatos por turno para entity_facts."""

from __future__ import annotations

import json
import time

import llm

SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {
            "type": "array",
            "maxItems": 4,
            "items": {
                "type": "object",
                "properties": {
                    "entity": {"type": "string"},
                    "fact": {"type": "string"},
                    "known_by": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": ["entity", "fact"],
            },
        }
    },
    "required": ["facts"],
}

SYSTEM = (
    "Voce extrai fatos canonicos de uma cena de RPG para memoria de longo prazo. "
    "Responda apenas JSON com a chave facts: no maximo 4 itens. Cada item tem "
    "entity (nome de personagem, lugar ou objeto), fact (uma frase curta, objetiva, "
    "sobre algo que mudou ou foi revelado nesta cena) e known_by (lista de quem "
    "presenciou). Nao invente: se nada relevante mudou, devolve facts vazio."
)


def parse_facts(raw):
    try:
        data = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return []
    items = data.get("facts") if isinstance(data, dict) else None
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        entity = str(item.get("entity") or "").strip()[:80]
        fact = str(item.get("fact") or "").strip()[:240]
        if not entity or not fact:
            continue
        known = item.get("known_by")
        if isinstance(known, list):
            known = [str(x).strip()[:60] for x in known if str(x).strip()][:6]
        else:
            known = []
        out.append({"entity": entity, "fact": fact, "known_by": known})
    return out[:4]


def save_facts(conn, sid, facts, turn=0):
    saved = 0
    for item in facts:
        cur = conn.execute(
            "INSERT OR IGNORE INTO entity_facts"
            " (session_id, entity, fact, known_by, source_turn, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (
                sid,
                item["entity"],
                item["fact"],
                json.dumps(item.get("known_by") or [], ensure_ascii=False),
                int(turn or 0),
                time.time(),
            ),
        )
        saved += cur.rowcount or 0
    return saved


async def auto_extract(sid):
    """Roda em segundo plano depois de um turno; nao bloqueia a resposta."""
    import db

    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE session_id=? "
            "AND role IN ('user','assistant') ORDER BY id DESC LIMIT 2",
            (sid,),
        ).fetchall()
        if len(rows) < 2:
            return 0
        rows = list(reversed(rows))
        convo = "\n".join(
            f"{r['role']}: {(r['content'] or '')[:700]}" for r in rows
        )
        raw = await llm.complete(
            llm.UTILITY_MODEL,
            [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": convo},
            ],
            False,
            {"temperature": 0.2, "num_ctx": 4096, "num_predict": 400},
            fmt=SCHEMA,
            base=llm.OLLAMA_UTILITY,
            force_utility=True,
        )
        facts = parse_facts(raw)
        saved = save_facts(conn, sid, facts)
        if saved:
            conn.commit()
        print(f"[knowledge] fatos extraidos: {len(facts)} novos: {saved}", flush=True)
        return saved
    except Exception as exc:  # noqa: BLE001
        print(f"[knowledge] extracao falhou: {exc}", flush=True)
        return 0
    finally:
        conn.close()
