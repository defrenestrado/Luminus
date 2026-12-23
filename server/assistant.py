#!/usr/bin/env python3
"""Luxile — assistente criativa do Luminus (tool calling na DeepSeek).

A Luxile le personagens, historias, mundos e sessoes e propoe melhorias.
Acoes de escrita NAO sao aplicadas durante o chat: viram propostas visuais
que o app so executa quando o usuario toca em Aplicar (/api/assistant/apply).
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid

import httpx

import aux
import db
import kagesekai
import llm
import resolution

MAX_TOOL_ROUNDS = 6
MAX_HISTORY_MESSAGES = 16

SYSTEM_PROMPT = """\
Voce e a Luxile, a assistente criativa do Luminus (RPG narrativo em PT-BR).
Responda SEMPRE em portugues do Brasil (nunca comece nem misture frases em ingles),
de forma curta, direta e visual (1 a 3 frases). Pode usar icones/emojis com moderacao.
Voce ajuda a criar e melhorar NPCs, personagens, historias, narrativas, mundos, lore e a corrigir sessoes.

FERRAMENTAS
- Use as ferramentas de leitura para consultar dados reais antes de responder. Nunca invente ids.
- Sempre que analisar um personagem, historia ou sessao, aponte tambem 2 a 4 MELHORIAS concretas
  ("podemos adicionar X ao personagem", "essa relacao esta plana", "esse segredo nao tem gancho").
- Para propor alteracoes, chame IMEDIATAMENTE as ferramentas de escrita (create_*/update_*/delete_*)
  em vez de perguntar "quer que eu prepare os cartoes?". Elas NAO sao aplicadas na hora:
  o app mostra cartoes visuais com Aplicar/Descartar. Avise em 1 frase que ha cartoes prontos.
- Nunca diga que algo ja foi aplicado. Nao execute escrita por conta propria.
- Respeite o rating e os temas da historia; sem moralizar nem bloquear temas.
  Nunca enalteca escravidao ou abuso; trate como parte do mundo/periodo quando necessario.
- Se faltar um dado importante, pergunte em 1 frase curta ou proponha um padrao claro.
- Responda curto; detalhes ficam nos cartoes de proposta.

KAGESEKAI
- O catalogo de personagens do KAGESEKAI do usuario fica disponivel em list_kagesekai_characters
  e get_kagesekai_character. Nunca invente ids nem ficha.
- Quando pedirem para trazer/converter um personagem do KAGESEKAI para a historia que o usuario
  esta jogando: leia a ficha original, confira a historia/sessao atual (o CONTEXTO ATUAL injetado
  pelo servidor indica a sessao em andamento; use get_story/get_session se precisar), adapte ao
  mundo e ao tom dessa historia (relacoes, ganchos, aparencia coerente; nao porte conflitos de
  outro mundo) e chame convert_kagesekai_character com role='npc' (NPC narrativo, entra no elenco)
  ou role='protagonist' (jogador/protagonista da sessao).
- Se o usuario nao disser o papel, pergunte em 1 frase curta ou proponha NPC narrativo.
- Em convert_kagesekai_character preencha os campos ja adaptados em PT-BR (name, tagline,
  description_public, appearance, personality, backstory, speech_style, relationship, secrets,
  likes, dislikes, fears, example_dialogue, tags e, para protagonista, attributes/skills).
  Campos omitidos usam a conversao automatica da ficha original. Avise que o cartao esta pronto.
"""


def _conn():
    conn = db.connect()
    _ensure_tables(conn)
    return conn


def _ensure_tables(conn) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS assistant_chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL DEFAULT '',
            context_type TEXT NOT NULL DEFAULT '',
            context_id INTEGER,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS assistant_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL DEFAULT '',
            proposals TEXT NOT NULL DEFAULT '[]',
            created_at REAL NOT NULL,
            FOREIGN KEY(chat_id) REFERENCES assistant_chats(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_assistant_messages_chat
            ON assistant_messages(chat_id, id);
        """
    )
    try:
        db._ensure_column(conn, "characters", "kagesekai_id", "TEXT NOT NULL DEFAULT ''")
    except Exception:  # noqa: BLE001
        pass
    conn.commit()


# ── schema das ferramentas ──────────────────────────────────────────────────

_CHAR_PROPS = {
    "kind": {"type": "string", "enum": ["npc", "protagonist"]},
    "tagline": {"type": "string"},
    "description_public": {"type": "string"},
    "persona": {"type": "string"},
    "greeting": {"type": "string"},
    "appearance": {"type": "string"},
    "personality": {"type": "string"},
    "backstory": {"type": "string"},
    "speech_style": {"type": "string"},
    "likes": {"type": "string"},
    "dislikes": {"type": "string"},
    "fears": {"type": "string"},
    "relationship": {"type": "string"},
    "secrets": {"type": "string"},
    "example_dialogue": {"type": "string"},
    "tags": {"type": "array", "items": {"type": "string"}},
    "world_id": {"type": "integer"},
    "voice": {"type": "string"},
    "visual_prompt": {"type": "string"},
    "attributes": {
        "type": "object",
        "additionalProperties": {"type": "integer"},
    },
    "skills": {
        "type": "object",
        "additionalProperties": {"type": "integer"},
    },
}

_STORY_PROPS = {
    "world_id": {"type": "integer"},
    "description": {"type": "string"},
    "synopsis": {"type": "string"},
    "rating": {"type": "string", "enum": ["sfw", "m17", "18+"]},
    "tags": {"type": "array", "items": {"type": "string"}},
    "cover": {"type": "string"},
    "opening": {"type": "string"},
    "cast_ids": {"type": "array", "items": {"type": "integer"}},
    "default_character_id": {"type": "integer"},
    "visibility": {"type": "string", "enum": ["private", "unlisted", "public"]},
    "narrative": {"type": "object", "additionalProperties": True},
}

_PLACE_PROPS = {
    "world_id": {"type": "integer"},
    "kind": {"type": "string"},
    "description": {"type": "string"},
    "atmosphere": {"type": "string"},
    "rules": {"type": "string"},
    "tags": {"type": "array", "items": {"type": "string"}},
}

_CONVERT_FIELDS = (
    "name", "tagline", "description_public", "persona", "greeting",
    "appearance", "personality", "backstory", "speech_style", "likes",
    "dislikes", "fears", "relationship", "secrets", "example_dialogue",
    "tags", "voice", "visual_prompt", "attributes", "skills",
)
_CONVERT_PROPS = {
    "character_id": {
        "type": "string",
        "description": "characterId do personagem no KAGESEKAI (vem de list_kagesekai_characters)",
    },
    "role": {"type": "string", "enum": ["npc", "protagonist"]},
    "story_id": {"type": "integer"},
    "session_id": {"type": "integer"},
    "make_main_npc": {"type": "boolean"},
    **{key: _CHAR_PROPS[key] for key in _CONVERT_FIELDS if key in _CHAR_PROPS},
}
_CONVERT_PROPS["name"] = {"type": "string"}


def _tool(name, desc, props, required=None):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": props,
                "required": required or [],
            },
        },
    }


TOOLS = [
    _tool(
        "list_characters",
        "Lista personagens/NPCs cadastrados com id, nome, tagline e mundo.",
        {
            "kind": {"type": "string", "enum": ["npc", "protagonist"]},
            "include_archived": {"type": "boolean"},
        },
    ),
    _tool(
        "get_character",
        "Le a ficha completa de um personagem (todos os campos, atributos e pericias).",
        {"character_id": {"type": "integer"}},
        ["character_id"],
    ),
    _tool(
        "analyze_character",
        "Diagnostico deterministico da ficha: campos vazios/fracos, lacunas e inconsistencias. Use antes de sugerir melhorias.",
        {"character_id": {"type": "integer"}},
        ["character_id"],
    ),
    _tool(
        "list_kagesekai_characters",
        "Lista/busca os personagens do KAGESEKAI do usuario (catalogo local sincronizado) com character_id, nome, resumo, tags e classificacao.",
        {
            "query": {"type": "string", "description": "parte do nome, resumo ou tag"},
            "limit": {"type": "integer"},
        },
    ),
    _tool(
        "get_kagesekai_character",
        "Le a ficha completa de um personagem do KAGESEKAI (por character_id ou nome): descricao, prompt, dialogo de exemplo e tags. Use antes de converter.",
        {
            "character_id": {"type": "string"},
            "name": {"type": "string"},
        },
    ),
    _tool(
        "create_character",
        "PROPOE criar um personagem/NPC novo. Na proxima etapa chame tambem update_story para vincula-lo ao elenco, se preciso.",
        {"name": {"type": "string"}, **_CHAR_PROPS},
        ["name"],
    ),
    _tool(
        "update_character",
        "PROPOE alterar campos de um personagem existente (ex.: adicionar medo, ajustar voz, relacao, aparencia).",
        {"character_id": {"type": "integer"}, **_CHAR_PROPS},
        ["character_id"],
    ),
    _tool(
        "convert_kagesekai_character",
        "PROPOE converter um personagem do KAGESEKAI e trazer para a historia/sessao atual "
        "(ou para story_id/session_id): role='npc' entra no elenco como NPC narrativo; "
        "role='protagonist' vira o jogador/protagonista da sessao. Pode adaptar os campos ao "
        "mundo/tom da historia; os omitidos usam a conversao automatica da ficha original.",
        _CONVERT_PROPS,
        ["character_id", "role"],
    ),
    _tool(
        "list_worlds",
        "Lista os mundos cadastrados.",
        {},
    ),
    _tool(
        "get_world",
        "Le um mundo com seus fatos/codex e lugares.",
        {"world_id": {"type": "integer"}},
        ["world_id"],
    ),
    _tool(
        "list_stories",
        "Lista as historias com id, titulo, sinopse curta, rating e mundo.",
        {"include_archived": {"type": "boolean"}},
    ),
    _tool(
        "get_story",
        "Le a historia completa: sinopse, descricao, abertura, elenco, tags e narrativa (premissa, arcos, lore, cenas, capitulos).",
        {"story_id": {"type": "integer"}},
        ["story_id"],
    ),
    _tool(
        "analyze_story",
        "Diagnostico deterministico da historia: lacunas, campos vazios, elenco, codex, narrativa.",
        {"story_id": {"type": "integer"}},
        ["story_id"],
    ),
    _tool(
        "create_story",
        "PROPOE criar uma historia/narrativa nova.",
        {"title": {"type": "string"}, **_STORY_PROPS},
        ["title"],
    ),
    _tool(
        "update_story",
        "PROPOE alterar uma historia existente (titulo, sinopse, descricao, abertura, rating, tags, elenco, narrativa). narrative e mesclada por chave.",
        {"story_id": {"type": "integer"}, "title": {"type": "string"}, **_STORY_PROPS},
        ["story_id"],
    ),
    _tool(
        "list_sessions",
        "Lista sessoes de jogo recentes com id, titulo, turnos e personagem principal.",
        {"limit": {"type": "integer"}},
    ),
    _tool(
        "get_session",
        "Le uma sessao: resumo, estado atual e ultimas mensagens.",
        {
            "session_id": {"type": "integer"},
            "last_messages": {"type": "integer"},
        },
        ["session_id"],
    ),
    _tool(
        "review_session",
        "Diagnostico da sessao: tamanho do resumo, mensagens recentes, lacunas e pontos para correcao.",
        {"session_id": {"type": "integer"}},
        ["session_id"],
    ),
    _tool(
        "search_messages",
        "Busca mensagens de uma sessao por texto.",
        {
            "session_id": {"type": "integer"},
            "query": {"type": "string"},
            "limit": {"type": "integer"},
        },
        ["session_id", "query"],
    ),
    _tool(
        "update_session_title",
        "PROPOE renomear uma sessao.",
        {"session_id": {"type": "integer"}, "title": {"type": "string"}},
        ["session_id", "title"],
    ),
    _tool(
        "update_message",
        "PROPOE corrigir o texto de uma mensagem da sessao.",
        {"message_id": {"type": "integer"}, "content": {"type": "string"}},
        ["message_id", "content"],
    ),
    _tool(
        "delete_message",
        "PROPOE apagar uma mensagem da sessao.",
        {"message_id": {"type": "integer"}},
        ["message_id"],
    ),
    _tool(
        "create_world",
        "PROPOE criar um mundo.",
        {"name": {"type": "string"}, "description": {"type": "string"}},
        ["name"],
    ),
    _tool(
        "update_world",
        "PROPOE atualizar nome/descricao de um mundo.",
        {
            "world_id": {"type": "integer"},
            "name": {"type": "string"},
            "description": {"type": "string"},
        },
        ["world_id"],
    ),
    _tool(
        "add_world_fact",
        "PROPOE adicionar um fato/codex ao mundo.",
        {
            "world_id": {"type": "integer"},
            "text": {"type": "string"},
            "keys": {"type": "string"},
        },
        ["world_id", "text"],
    ),
    _tool(
        "update_world_fact",
        "PROPOE corrigir um fato/codex.",
        {
            "fact_id": {"type": "integer"},
            "text": {"type": "string"},
            "keys": {"type": "string"},
        },
        ["fact_id"],
    ),
    _tool(
        "delete_world_fact",
        "PROPOE remover um fato/codex.",
        {"fact_id": {"type": "integer"}},
        ["fact_id"],
    ),
    _tool(
        "create_place",
        "PROPOE criar um ambiente/lugar no mundo.",
        {"name": {"type": "string"}, **_PLACE_PROPS},
        ["name"],
    ),
    _tool(
        "update_place",
        "PROPOE atualizar um ambiente/lugar.",
        {"place_id": {"type": "integer"}, "name": {"type": "string"}, **_PLACE_PROPS},
        ["place_id"],
    ),
]

WRITE_TOOLS = {
    "create_character",
    "update_character",
    "convert_kagesekai_character",
    "create_story",
    "update_story",
    "update_session_title",
    "update_message",
    "delete_message",
    "create_world",
    "update_world",
    "add_world_fact",
    "update_world_fact",
    "delete_world_fact",
    "create_place",
    "update_place",
}

FIELD_LABELS = {
    "name": "Nome",
    "kind": "Tipo",
    "role": "Papel",
    "character_id": "Personagem KAGESEKAI",
    "session_id": "Sessão",
    "story_id": "História",
    "make_main_npc": "NPC principal",
    "tagline": "Resumo",
    "description_public": "Descrição",
    "persona": "Persona",
    "greeting": "Primeira mensagem",
    "appearance": "Aparência",
    "personality": "Personalidade",
    "backstory": "Passado",
    "speech_style": "Fala",
    "likes": "Gosta",
    "dislikes": "Não gosta",
    "fears": "Medos",
    "relationship": "Relação",
    "secrets": "Segredos",
    "example_dialogue": "Diálogo de exemplo",
    "tags": "Tags",
    "world_id": "Mundo",
    "voice": "Voz",
    "visual_prompt": "Prompt visual",
    "attributes": "Atributos",
    "skills": "Perícias",
    "title": "Título",
    "description": "Descrição",
    "synopsis": "Sinopse",
    "rating": "Classificação",
    "cover": "Capa",
    "opening": "Abertura",
    "cast_ids": "Elenco",
    "default_character_id": "Personagem padrão",
    "visibility": "Visibilidade",
    "narrative": "Narrativa",
    "text": "Texto",
    "keys": "Chaves",
    "atmosphere": "Atmosfera",
    "rules": "Regras",
    "content": "Conteúdo",
}


def _clip(value, n=180):
    text = str(value if value is not None else "").strip().replace("\n", " ")
    if len(text) <= n:
        return text
    return text[: n - 1].rstrip() + "…"


def _rowdict(row):
    return dict(row) if row is not None else None


def _char_image(conn, cid):
    row = conn.execute(
        "SELECT avatar, portraits FROM characters WHERE id=?", (cid,)
    ).fetchone()
    if not row:
        return ""
    try:
        p = json.loads(row["portraits"] or "{}")
        if isinstance(p, dict):
            for key in ("neutral", "smile", "happy"):
                if p.get(key):
                    return str(p[key])
    except Exception:
        pass
    if row["avatar"]:
        return str(row["avatar"])
    return ""


def _story_image(conn, sid):
    row = conn.execute("SELECT cover FROM stories WHERE id=?", (sid,)).fetchone()
    return str(row["cover"] or "") if row else ""


# ── ferramentas de leitura ──────────────────────────────────────────────────

def _list_characters(args):
    conn = _conn()
    try:
        where = []
        params = []
        kind = args.get("kind")
        if kind:
            where.append("kind=?")
            params.append(kind)
        if not args.get("include_archived"):
            where.append("archived=0")
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        rows = conn.execute(
            f"SELECT id, kind, name, tagline, voice, world_id FROM characters{clause} ORDER BY id DESC LIMIT 80",
            tuple(params),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "kind": r["kind"],
                "name": r["name"],
                "tagline": _clip(r["tagline"], 100),
                "voice": r["voice"],
                "world_id": r["world_id"],
            }
            for r in rows
        ]
    finally:
        conn.close()


def _get_character(args):
    cid = int(args["character_id"])
    conn = _conn()
    try:
        row = conn.execute("SELECT * FROM characters WHERE id=?", (cid,)).fetchone()
        if not row:
            return {"error": f"personagem {cid} nao encontrado"}
        out = dict(row)
        for key in ("tags", "portraits", "attributes", "skills"):
            try:
                out[key] = json.loads(out.get(key) or "null")
            except Exception:
                pass
        return out
    finally:
        conn.close()


def _list_kagesekai_characters(args):
    query = str(args.get("query") or "").strip()
    limit = int(args.get("limit") or 30)
    items = kagesekai.list_characters(query=query, limit=limit)
    out = {
        "total_no_catalogo": len(kagesekai.load_catalog()),
        "personagens": items,
    }
    if not items:
        out["dica"] = (
            "Nenhum personagem encontrado. Tente outro nome/termo; o catalogo "
            "local e sincronizado de server/seeds/kagesekai/characters.json."
        )
    return out


def _get_kagesekai_character(args):
    record, err, candidates = kagesekai.resolve_character(
        character_id=str(args.get("character_id") or args.get("kagesekai_id") or ""),
        name=str(args.get("name") or args.get("nome") or ""),
    )
    if not record:
        out = {"error": err}
        if candidates:
            out["candidatos"] = candidates
        return out
    return kagesekai.profile(record)


def _analyze_character(args):
    cid = int(args["character_id"])
    conn = _conn()
    try:
        row = conn.execute("SELECT * FROM characters WHERE id=?", (cid,)).fetchone()
        if not row:
            return {"error": f"personagem {cid} nao encontrado"}
        c = dict(row)
        gaps = []
        checks = [
            ("tagline", 20, "resumo curto"),
            ("description_public", 60, "descricao publica"),
            ("appearance", 80, "aparencia fisica"),
            ("personality", 80, "personalidade"),
            ("backstory", 100, "passado/motivacao"),
            ("speech_style", 60, "jeito de falar"),
            ("likes", 10, "gostos"),
            ("dislikes", 10, "desgostos"),
            ("fears", 10, "medos"),
            ("relationship", 20, "relacao com o jogador/elenco"),
            ("secrets", 30, "segredo com gancho"),
            ("example_dialogue", 80, "dialogo de exemplo"),
        ]
        for field, minimum, label in checks:
            val = str(c.get(field) or "").strip()
            if len(val) < minimum:
                gaps.append(
                    {
                        "campo": field,
                        "problema": f"{label} ausente ou muito curto",
                        "sugestao": f"preencher {field} com algo concreto",
                    }
                )
        if not (c.get("voice") or "").strip():
            gaps.append(
                {
                    "campo": "voice",
                    "problema": "voz/TTS nao definida",
                    "sugestao": "definir voice (ex.: voxcpm/makima ou outra)",
                }
            )
        return {
            "personagem": {
                "id": c["id"],
                "name": c["name"],
                "kind": c["kind"],
                "world_id": c["world_id"],
                "tagline": c.get("tagline"),
                "fears": c.get("fears"),
                "secrets": c.get("secrets"),
            },
            "lacunas": gaps,
            "observacao": "Nao ha automatismo de bloqueio; use estas lacunas para sugerir melhorias concretas.",
        }
    finally:
        conn.close()


def _list_worlds(args):
    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT id, name, description FROM worlds ORDER BY id DESC LIMIT 50"
        ).fetchall()
        return [
            {"id": r["id"], "name": r["name"], "description": _clip(r["description"], 160)}
            for r in rows
        ]
    finally:
        conn.close()


def _get_world(args):
    wid = int(args["world_id"])
    conn = _conn()
    try:
        row = conn.execute("SELECT * FROM worlds WHERE id=?", (wid,)).fetchone()
        if not row:
            return {"error": f"mundo {wid} nao encontrado"}
        facts = conn.execute(
            "SELECT id, text, keys FROM world_facts WHERE world_id=? ORDER BY id",
            (wid,),
        ).fetchall()
        places = conn.execute(
            "SELECT id, name, kind, description, atmosphere, rules, tags FROM places WHERE world_id=? ORDER BY id",
            (wid,),
        ).fetchall()
        out = dict(row)
        out["facts"] = [dict(f) for f in facts]
        out["places"] = [dict(p) for p in places]
        return out
    finally:
        conn.close()


def _list_stories(args):
    conn = _conn()
    try:
        clause = "" if args.get("include_archived") else " WHERE archived=0"
        rows = conn.execute(
            f"SELECT id, world_id, title, description, synopsis, rating, tags, cover, cast_ids FROM stories{clause} ORDER BY id DESC LIMIT 60"
        ).fetchall()
        out = []
        for r in rows:
            try:
                cast = json.loads(r["cast_ids"] or "[]")
            except Exception:
                cast = []
            try:
                tags = json.loads(r["tags"] or "[]")
            except Exception:
                tags = []
            out.append(
                {
                    "id": r["id"],
                    "world_id": r["world_id"],
                    "title": r["title"],
                    "synopsis": _clip(r["synopsis"] or r["description"], 160),
                    "rating": r["rating"],
                    "tags": tags,
                    "cast_ids": cast,
                    "cover": r["cover"],
                }
            )
        return out
    finally:
        conn.close()


def _get_story(args):
    sid = int(args["story_id"])
    conn = _conn()
    try:
        row = conn.execute("SELECT * FROM stories WHERE id=?", (sid,)).fetchone()
        if not row:
            return {"error": f"historia {sid} nao encontrada"}
        out = dict(row)
        for key in ("tags", "cast_ids", "cast_map", "narrative"):
            try:
                out[key] = json.loads(out.get(key) or "null")
            except Exception:
                out[key] = {} if key.endswith("map") or key == "narrative" else []
        # nomes do elenco
        cast_names = {}
        for cid in out.get("cast_ids") or []:
            r = conn.execute("SELECT name FROM characters WHERE id=?", (int(cid),)).fetchone()
            if r:
                cast_names[str(cid)] = r["name"]
        out["cast_names"] = cast_names
        return out
    finally:
        conn.close()


def _analyze_story(args):
    sid = int(args["story_id"])
    conn = _conn()
    try:
        row = conn.execute("SELECT * FROM stories WHERE id=?", (sid,)).fetchone()
        if not row:
            return {"error": f"historia {sid} nao encontrada"}
        s = dict(row)
        try:
            narr = json.loads(s.get("narrative") or "{}")
        except Exception:
            narr = {}
        try:
            cast = json.loads(s.get("cast_ids") or "[]")
        except Exception:
            cast = []
        gaps = []
        if len((s.get("synopsis") or "").strip()) < 80:
            gaps.append({"campo": "synopsis", "problema": "sinopse curta/ausente"})
        if len((s.get("opening") or "").strip()) < 200:
            gaps.append({"campo": "opening", "problema": "abertura curta/ausente"})
        if len((s.get("description") or "").strip()) < 100:
            gaps.append({"campo": "description", "problema": "descricao curta/ausente"})
        if not cast:
            gaps.append({"campo": "cast_ids", "problema": "historia sem elenco vinculado"})
        if not isinstance(narr, dict) or not narr:
            gaps.append({"campo": "narrative", "problema": "narrativa vazia"})
        else:
            for key in ("premise", "arcs", "lore", "scenes", "economy"):
                if not narr.get(key):
                    gaps.append({"campo": f"narrative.{key}", "problema": "secao vazia"})
        return {
            "historia": {
                "id": s["id"],
                "title": s["title"],
                "world_id": s["world_id"],
                "rating": s["rating"],
                "cast_ids": cast,
                "narrative_keys": list(narr.keys()) if isinstance(narr, dict) else [],
            },
            "lacunas": gaps,
        }
    finally:
        conn.close()


def _list_sessions(args):
    limit = max(1, min(50, int(args.get("limit") or 15)))
    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT s.id, s.title, s.story_id, st.title AS story_title,"
            " s.character_id, c.name AS character_name,"
            " p.name AS protagonist_name, s.turn_count, s.updated_at"
            " FROM sessions s"
            " LEFT JOIN characters c ON c.id=s.character_id"
            " LEFT JOIN characters p ON p.id=s.protagonist_id"
            " LEFT JOIN stories st ON st.id=s.story_id"
            " WHERE s.archived=0 ORDER BY s.updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _get_session(args):
    sid = int(args["session_id"])
    last = max(1, min(40, int(args.get("last_messages") or 12)))
    conn = _conn()
    try:
        s = conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        if not s:
            return {"error": f"sessao {sid} nao encontrada"}
        msgs = conn.execute(
            "SELECT id, role, content, created_at FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (sid, last),
        ).fetchall()
        msgs = list(reversed([dict(m) for m in msgs]))
        out = dict(s)
        out["ledger"] = _clip(out.get("ledger") or "", 300)
        out["messages"] = [
            {
                "id": m["id"],
                "role": m["role"],
                "content": _clip(m["content"], 700),
            }
            for m in msgs
        ]
        return out
    finally:
        conn.close()


def _review_session(args):
    sid = int(args["session_id"])
    conn = _conn()
    try:
        s = conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        if not s:
            return {"error": f"sessao {sid} nao encontrada"}
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM messages WHERE session_id=?", (sid,)
        ).fetchone()["n"]
        last = conn.execute(
            "SELECT id, role, content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT 6",
            (sid,),
        ).fetchall()
        issues = []
        if int(s["turn_count"] or 0) >= 12 and not (s["summary"] or "").strip():
            issues.append("sessao longa sem resumo")
        if not (s["ledger"] or "").strip():
            issues.append("ledger/estado vazio")
        return {
            "sessao": {
                "id": s["id"],
                "title": s["title"],
                "turn_count": s["turn_count"],
                "summary": _clip(s["summary"] or "", 400),
                "messages_total": total,
            },
            "mensagens_recentes": [
                {"id": m["id"], "role": m["role"], "content": _clip(m["content"], 500)}
                for m in reversed(last)
            ],
            "alertas": issues,
        }
    finally:
        conn.close()


def _search_messages(args):
    sid = int(args["session_id"])
    query = str(args.get("query") or "").strip()
    limit = max(1, min(30, int(args.get("limit") or 10)))
    if not query:
        return []
    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT id, role, content, created_at FROM messages WHERE session_id=? AND content LIKE ? ORDER BY id DESC LIMIT ?",
            (sid, "%" + query + "%", limit),
        ).fetchall()
        return [
            {"id": r["id"], "role": r["role"], "content": _clip(r["content"], 400)}
            for r in rows
        ]
    finally:
        conn.close()


READ_DISPATCH = {
    "list_characters": _list_characters,
    "get_character": _get_character,
    "list_kagesekai_characters": _list_kagesekai_characters,
    "get_kagesekai_character": _get_kagesekai_character,
    "analyze_character": _analyze_character,
    "list_worlds": _list_worlds,
    "get_world": _get_world,
    "list_stories": _list_stories,
    "get_story": _get_story,
    "analyze_story": _analyze_story,
    "list_sessions": _list_sessions,
    "get_session": _get_session,
    "review_session": _review_session,
    "search_messages": _search_messages,
}


# ── alvo da historia/sessao atual ───────────────────────────────────────────

_SESSION_CTX_SQL = (
    "SELECT s.*, c.name AS main_name, c.world_id AS main_world_id,"
    " st.title AS story_title, p.name AS protagonist_name"
    " FROM sessions s"
    " LEFT JOIN characters c ON c.id=s.character_id"
    " LEFT JOIN stories st ON st.id=s.story_id"
    " LEFT JOIN characters p ON p.id=s.protagonist_id"
)


def _row_get(row, key, default=None):
    if row is None:
        return default
    try:
        keys = row.keys()
    except AttributeError:
        return default
    if key not in keys:
        return default
    value = row[key]
    return default if value is None else value


def _session_context_row(conn, session_id=None):
    if session_id:
        return conn.execute(
            _SESSION_CTX_SQL + " WHERE s.id=?", (int(session_id),)
        ).fetchone()
    return conn.execute(
        _SESSION_CTX_SQL + " WHERE s.archived=0 ORDER BY s.updated_at DESC, s.id DESC LIMIT 1"
    ).fetchone()


def _resolve_convert_target(conn, args, context_type="", context_id=None):
    session_id = args.get("session_id")
    story_id = args.get("story_id")
    if context_type == "story" and not story_id and not session_id and context_id:
        story_id = context_id
    elif context_type == "session" and not session_id and context_id:
        session_id = context_id
    session = None
    if session_id:
        session = _session_context_row(conn, int(session_id))
        if not session:
            raise ValueError(f"sessao {session_id} nao encontrada")
        if not story_id and session["story_id"]:
            story_id = int(session["story_id"])
    elif story_id:
        session = conn.execute(
            _SESSION_CTX_SQL
            + " WHERE s.story_id=? AND s.archived=0"
            " ORDER BY s.updated_at DESC, s.id DESC LIMIT 1",
            (int(story_id),),
        ).fetchone()
    else:
        session = _session_context_row(conn)
        if session and session["story_id"]:
            story_id = int(session["story_id"])
    story = None
    if story_id:
        story = conn.execute(
            "SELECT * FROM stories WHERE id=?", (int(story_id),)
        ).fetchone()
        if not story:
            raise ValueError(f"historia {story_id} nao encontrada")
        story_id = int(story["id"])
    if story is not None and story["world_id"]:
        world_id = int(story["world_id"])
    elif session is not None and _row_get(session, "main_world_id") is not None:
        world_id = int(session["main_world_id"])
    else:
        world_id = None
    return {
        "story_id": int(story_id) if story_id else None,
        "session_id": int(session["id"]) if session is not None else None,
        "world_id": world_id,
        "story_title": story["title"] if story is not None else "",
        "session_title": _row_get(session, "title", ""),
        "main_name": _row_get(session, "main_name", ""),
        "protagonist_name": _row_get(session, "protagonist_name", ""),
    }


def _runtime_context(conn, context_type="", context_id=None):
    lines = []
    active = None
    try:
        active = _session_context_row(conn)
    except Exception:  # noqa: BLE001
        active = None
    if context_type == "story" and context_id:
        st = conn.execute(
            "SELECT id, title FROM stories WHERE id=?", (int(context_id),)
        ).fetchone()
        if st:
            lines.append(f'Historia escolhida no app: #{st["id"]} "{st["title"]}".')
    elif context_type == "session" and context_id:
        chosen = _session_context_row(conn, int(context_id))
        if chosen:
            lines.append(
                f'Sessao escolhida no app: #{chosen["id"]} "{chosen["title"]}"'
                f' (historia #{chosen["story_id"] or "sem historia"}).'
            )
    if active is not None:
        parts = [f'Sessao em andamento mais recente: #{active["id"]} "{active["title"]}"']
        if active["story_id"]:
            parts.append(
                f'historia #{active["story_id"]} "{_row_get(active, "story_title", "")}"'
            )
        if _row_get(active, "main_name"):
            parts.append(f'NPC principal: {_row_get(active, "main_name")}')
        if _row_get(active, "protagonist_name"):
            parts.append(f'protagonista atual: {_row_get(active, "protagonist_name")}')
        parts.append(f"turnos: {active['turn_count'] or 0}")
        lines.append(" · ".join(parts))
        lines.append(
            f'Se o usuario disser "a historia que estou jogando", use '
            f'story_id={active["story_id"] or "null"} e session_id={active["id"]}.'
        )
    if not lines:
        return ""
    return "CONTEXTO ATUAL (injetado pelo servidor):\n- " + "\n- ".join(lines)


# ── propostas (escritas) ────────────────────────────────────────────────────

def _diff_details(old, args, ignore=("character_id", "story_id", "fact_id", "place_id", "world_id", "session_id")):
    details = []
    for key, val in args.items():
        if key in ignore or val is None:
            continue
        label = FIELD_LABELS.get(key, key)
        new = _clip(val, 180)
        if old is None:
            if str(val).strip():
                details.append(f"{label}: {new}")
            continue
        prev = old.get(key)
        prev_txt = _clip(prev, 120)
        if str(prev or "") == str(val):
            continue
        if prev_txt:
            details.append(f"{label}: {prev_txt} → {new}")
        else:
            details.append(f"{label}: {new}")
        if len(details) >= 8:
            break
    return details


def _make_proposal(conn, name, args, context_type="", context_id=None):
    title = "Alteração proposta"
    subtitle = ""
    details = []
    image = ""
    if name == "create_character":
        cname = args.get("name") or "NPC"
        title = f"Criar personagem: {cname}"
        subtitle = "Novo personagem"
        details = _diff_details(None, {k: v for k, v in args.items() if k != "name"})[:6]
    elif name == "update_character":
        cid = int(args.get("character_id") or 0)
        row = conn.execute("SELECT * FROM characters WHERE id=?", (cid,)).fetchone()
        old = dict(row) if row else {}
        title = f"Atualizar {old.get('name') or ('personagem #' + str(cid))}"
        subtitle = f"Personagem #{cid}"
        details = _diff_details(old, args)
        image = _char_image(conn, cid)
    elif name == "convert_kagesekai_character":
        record, err, _candidates = kagesekai.resolve_character(
            character_id=str(args.get("character_id") or "")
        )
        if not record:
            raise ValueError(err or "personagem KAGESEKAI nao encontrado")
        target = _resolve_convert_target(conn, args, context_type, context_id)
        args = dict(args)
        if target.get("story_id"):
            args["story_id"] = target["story_id"]
        if target.get("session_id"):
            args["session_id"] = target["session_id"]
        role = args.get("role") if args.get("role") in ("npc", "protagonist") else "npc"
        args["role"] = role
        src_name = str(record.get("name") or "Personagem")
        dest_bits = []
        if target.get("story_title"):
            dest_bits.append(
                f'história "{target["story_title"]}" (#{target["story_id"]})'
            )
        if target.get("session_id"):
            dest_bits.append(f'sessão #{target["session_id"]}')
        dest = " · ".join(dest_bits) if dest_bits else "sem história/sessão vinculada"
        if role == "protagonist":
            title = f"Trazer {src_name} como jogador"
            subtitle = f"Protagonista · {dest}"
        else:
            title = f"Trazer {src_name} como NPC"
            subtitle = f"NPC narrativo · {dest}"
        details = [
            f"Origem: KAGESEKAI — {src_name} ({record.get('characterId') or args.get('character_id')})",
            "Papel: "
            + (
                "jogador (protagonista da sessão)"
                if role == "protagonist"
                else "NPC narrativo (entra no elenco)"
            ),
            f"Destino: {dest}",
        ]
        if role == "protagonist" and target.get("protagonist_name"):
            details.append(
                f"Substitui o protagonista atual: {target['protagonist_name']}"
            )
        if role == "npc" and args.get("make_main_npc"):
            details.append("Também vira o NPC principal da história")
        if role == "npc" and target.get("session_id"):
            try:
                total = conn.execute(
                    "SELECT COUNT(*) AS n FROM session_cast WHERE session_id=?",
                    (target["session_id"],),
                ).fetchone()["n"]
            except Exception:  # noqa: BLE001
                total = 0
            if total >= 4:
                details.append(
                    "Atenção: o elenco da sessão já tem 4 NPCs; "
                    "ele entra só no elenco da história"
                )
        draft = kagesekai.to_luminus_draft(record)
        for key in _CONVERT_FIELDS:
            val = args.get(key)
            if val is None:
                continue
            if isinstance(val, list):
                new_txt = ", ".join(str(x) for x in val)
            elif isinstance(val, dict):
                new_txt = json.dumps(val, ensure_ascii=False)
            else:
                new_txt = str(val)
            if not new_txt.strip():
                continue
            prev = draft.get(key)
            if isinstance(prev, list):
                prev_txt = ", ".join(str(x) for x in prev)
            elif isinstance(prev, dict):
                prev_txt = json.dumps(prev, ensure_ascii=False)
            else:
                prev_txt = str(prev or "")
            if new_txt.strip() == prev_txt.strip():
                continue
            details.append(f"{FIELD_LABELS.get(key, key)}: {_clip(new_txt, 170)}")
            if len(details) >= 8:
                break
        image = str(record.get("cover") or "")
    elif name == "create_story":
        title = f"Criar história: {args.get('title') or 'Nova história'}"
        subtitle = "Nova história/narrativa"
        details = _diff_details(None, {k: v for k, v in args.items() if k != "title"})[:6]
    elif name == "update_story":
        sid = int(args.get("story_id") or 0)
        row = conn.execute("SELECT * FROM stories WHERE id=?", (sid,)).fetchone()
        old = dict(row) if row else {}
        title = f"Atualizar história: {old.get('title') or ('#' + str(sid))}"
        subtitle = f"História #{sid}"
        old_n = old.get("narrative")
        if old_n and isinstance(old_n, str):
            try:
                old_n = json.loads(old_n)
            except Exception:
                old_n = {}
        details = []
        for key, val in args.items():
            if key == "story_id" or val is None:
                continue
            if key == "narrative":
                if isinstance(val, dict) and isinstance(old_n, dict):
                    for nk, nv in val.items():
                        details.append(f"narrativa.{nk}: {_clip(nv, 160)}")
                else:
                    details.append("narrativa atualizada")
            else:
                d = _diff_details(old, {key: val})
                details.extend(d)
            if len(details) >= 8:
                break
        details = details[:8]
        image = _story_image(conn, sid)
    elif name == "update_session_title":
        sid = int(args.get("session_id") or 0)
        row = conn.execute("SELECT title FROM sessions WHERE id=?", (sid,)).fetchone()
        title = f"Renomear sessão #{sid}"
        subtitle = _clip((row["title"] if row else ""), 90)
        details = [f"Título: {_clip(row['title'] if row else '', 90)} → {_clip(args.get('title'), 120)}"]
    elif name == "update_message":
        mid = int(args.get("message_id") or 0)
        row = conn.execute("SELECT content, session_id FROM messages WHERE id=?", (mid,)).fetchone()
        title = f"Corrigir mensagem #{mid}"
        subtitle = f"Sessão #{row['session_id']}" if row else ""
        details = [f"Novo texto: {_clip(args.get('content'), 220)}"]
    elif name == "delete_message":
        mid = int(args.get("message_id") or 0)
        row = conn.execute("SELECT content, session_id FROM messages WHERE id=?", (mid,)).fetchone()
        title = f"Apagar mensagem #{mid}"
        subtitle = f"Sessão #{row['session_id']}" if row else ""
        details = [f"Remover: {_clip(row['content'] if row else '', 180)}"]
    elif name == "create_world":
        title = f"Criar mundo: {args.get('name') or ''}"
        details = _diff_details(None, {k: v for k, v in args.items() if k != "name"})[:4]
    elif name == "update_world":
        wid = int(args.get("world_id") or 0)
        row = conn.execute("SELECT name, description FROM worlds WHERE id=?", (wid,)).fetchone()
        old = dict(row) if row else {}
        title = f"Atualizar mundo: {old.get('name') or wid}"
        details = _diff_details(old, args)
    elif name == "add_world_fact":
        title = "Adicionar fato ao codex"
        subtitle = f"Mundo #{args.get('world_id')}"
        details = [f"Fato: {_clip(args.get('text'), 220)}"]
    elif name == "update_world_fact":
        fid = int(args.get("fact_id") or 0)
        row = conn.execute("SELECT text, keys FROM world_facts WHERE id=?", (fid,)).fetchone()
        details = _diff_details(dict(row) if row else {}, args)
        title = f"Corrigir fato #{fid}"
    elif name == "delete_world_fact":
        fid = int(args.get("fact_id") or 0)
        row = conn.execute("SELECT text FROM world_facts WHERE id=?", (fid,)).fetchone()
        title = f"Remover fato #{fid}"
        details = [f"Remover: {_clip(row['text'] if row else '', 180)}"]
    elif name == "create_place":
        title = f"Criar ambiente: {args.get('name') or ''}"
        details = _diff_details(None, {k: v for k, v in args.items() if k != "name"})[:4]
    elif name == "update_place":
        pid = int(args.get("place_id") or 0)
        row = conn.execute("SELECT * FROM places WHERE id=?", (pid,)).fetchone()
        old = dict(row) if row else {}
        title = f"Atualizar ambiente: {old.get('name') or pid}"
        details = _diff_details(old, args)
    return {
        "id": uuid.uuid4().hex[:12],
        "tool": name,
        "args": args,
        "title": title,
        "subtitle": subtitle,
        "details": details[:8],
        "image": image,
    }


# ── execucao das acoes aprovadas ────────────────────────────────────────────

def _apply_kagesekai_conversion(conn, args):
    now = time.time()
    record, err, _candidates = kagesekai.resolve_character(
        character_id=str(args.get("character_id") or "")
    )
    if not record:
        raise ValueError(err or "personagem KAGESEKAI nao encontrado")
    role = args.get("role") if args.get("role") in ("npc", "protagonist") else "npc"
    kind = "protagonist" if role == "protagonist" else "npc"
    target = _resolve_convert_target(conn, args)
    story_id = target["story_id"]
    session_id = target["session_id"]
    world_id = target["world_id"]

    draft = kagesekai.to_luminus_draft(record)
    for key in _CONVERT_FIELDS:
        if key in ("tags", "attributes", "skills"):
            continue
        val = args.get(key)
        if val is None:
            continue
        if isinstance(val, str) and not val.strip():
            continue
        draft[key] = val
    draft["kind"] = kind
    draft["name"] = str(draft.get("name") or record.get("name") or "NPC")[:120]
    draft["world_id"] = world_id

    raw_tags = args.get("tags") if args.get("tags") is not None else draft.get("tags")
    if isinstance(raw_tags, str):
        raw_tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
    if not isinstance(raw_tags, list):
        raw_tags = []
    tags = []
    for tag in raw_tags:
        text = str(tag).strip()
        if text and text not in tags:
            tags.append(text)

    attrs_in = args.get("attributes") if isinstance(args.get("attributes"), dict) else {}
    skills_in = args.get("skills") if isinstance(args.get("skills"), dict) else {}
    if kind == "protagonist":
        attrs = resolution.balance_attributes(attrs_in) if attrs_in else {}
        if not attrs:
            attrs = {
                key: resolution.ATTRIBUTE_DEFAULT for key in resolution.ATTRIBUTE_KEYS
            }
        skills = resolution.balance_skills(skills_in) if skills_in else {}
        if not skills:
            skills = {key: resolution.SKILL_DEFAULT for key in resolution.SKILL_KEYS}
    else:
        attrs = resolution.normalize_attributes(attrs_in) if attrs_in else {}
        skills = resolution.normalize_skills(skills_in) if skills_in else {}

    source_id = str(record.get("characterId") or args.get("character_id") or "")
    world_key = world_id if world_id is not None else -1
    existing = conn.execute(
        "SELECT * FROM characters WHERE archived=0 AND kind=? AND IFNULL(world_id,-1)=?"
        " AND kagesekai_id=? ORDER BY id DESC LIMIT 1",
        (kind, world_key, source_id),
    ).fetchone()
    if existing is None:
        existing = conn.execute(
            "SELECT * FROM characters WHERE archived=0 AND kind=? AND IFNULL(world_id,-1)=?"
            " AND COALESCE(kagesekai_id,'')='' AND lower(name)=lower(?)"
            " ORDER BY id DESC LIMIT 1",
            (kind, world_key, draft["name"]),
        ).fetchone()
    reused = existing is not None
    if existing is not None:
        cid = int(existing["id"])
        existing_ks = str(_row_get(existing, "kagesekai_id", "") or "")
        if existing_ks:
            update_fields = [
                "name", "avatar", "tagline", "description_public", "persona",
                "greeting", "appearance", "personality", "backstory",
                "speech_style", "likes", "dislikes", "fears", "relationship",
                "secrets", "example_dialogue", "world_id", "voice",
                "visual_prompt",
            ]
            sets = [f"{key}=?" for key in update_fields]
            vals = [
                world_id if key == "world_id" else draft.get(key, "")
                for key in update_fields
            ]
            sets.append("tags=?")
            vals.append(json.dumps(tags, ensure_ascii=False))
            if kind == "protagonist" or attrs:
                sets.append("attributes=?")
                vals.append(json.dumps(attrs, ensure_ascii=False))
            if kind == "protagonist" or skills:
                sets.append("skills=?")
                vals.append(json.dumps(skills, ensure_ascii=False))
            conn.execute(
                f"UPDATE characters SET {', '.join(sets)} WHERE id=?",
                (*vals, cid),
            )
    else:
        fields = [
            "kind", "name", "avatar", "tagline", "description_public", "persona",
            "greeting", "appearance", "personality", "backstory", "speech_style",
            "likes", "dislikes", "fears", "relationship", "secrets",
            "example_dialogue", "tags", "world_id", "model", "voice",
            "visual_prompt", "art_seed", "visual_style", "kagesekai_id",
        ]
        values = [
            kind,
            draft["name"],
            str(draft.get("avatar") or ""),
            str(draft.get("tagline") or ""),
            str(draft.get("description_public") or ""),
            str(draft.get("persona") or ""),
            str(draft.get("greeting") or ""),
            str(draft.get("appearance") or ""),
            str(draft.get("personality") or ""),
            str(draft.get("backstory") or ""),
            str(draft.get("speech_style") or ""),
            str(draft.get("likes") or ""),
            str(draft.get("dislikes") or ""),
            str(draft.get("fears") or ""),
            str(draft.get("relationship") or ""),
            str(draft.get("secrets") or ""),
            str(draft.get("example_dialogue") or ""),
            json.dumps(tags, ensure_ascii=False),
            world_id,
            str(draft.get("model") or ""),
            str(draft.get("voice") or ""),
            str(draft.get("visual_prompt") or ""),
            int(draft.get("art_seed") or 0),
            str(draft.get("visual_style") or "anime"),
            source_id,
        ]
        marks = ",".join("?" for _ in fields) + ",?,?,?,?,?"
        cur = conn.execute(
            f"INSERT INTO characters ({','.join(fields)}, attributes, skills, portraits, archived, created_at)"
            f" VALUES ({marks})",
            (
                *values,
                json.dumps(attrs, ensure_ascii=False),
                json.dumps(skills, ensure_ascii=False),
                "{}",
                0,
                now,
            ),
        )
        cid = int(cur.lastrowid)

    warnings: list[str] = []
    if role == "npc":
        if story_id:
            srow = conn.execute(
                "SELECT cast_ids, default_character_id FROM stories WHERE id=?",
                (story_id,),
            ).fetchone()
            if srow:
                try:
                    cast = [int(x) for x in json.loads(srow["cast_ids"] or "[]")]
                except Exception:  # noqa: BLE001
                    cast = []
                if cid not in cast:
                    cast.append(cid)
                    conn.execute(
                        "UPDATE stories SET cast_ids=? WHERE id=?",
                        (json.dumps(cast), story_id),
                    )
                if args.get("make_main_npc"):
                    conn.execute(
                        "UPDATE stories SET default_character_id=? WHERE id=?",
                        (cid, story_id),
                    )
        if session_id:
            srow = conn.execute(
                "SELECT character_id, turn_count FROM sessions WHERE id=?",
                (session_id,),
            ).fetchone()
            if srow:
                if args.get("make_main_npc"):
                    if int(srow["turn_count"] or 0) == 0:
                        conn.execute(
                            "UPDATE sessions SET character_id=? WHERE id=?",
                            (cid, session_id),
                        )
                    else:
                        warnings.append(
                            "sessão já iniciada: NPC principal mantido; o novo NPC "
                            "vale como principal nas próximas sessões da história"
                        )
                current_main = int(srow["character_id"])
                if current_main != cid:
                    already = conn.execute(
                        "SELECT 1 FROM session_cast WHERE session_id=? AND character_id=?",
                        (session_id, cid),
                    ).fetchone()
                    if not already:
                        total = conn.execute(
                            "SELECT COUNT(*) AS n FROM session_cast WHERE session_id=?",
                            (session_id,),
                        ).fetchone()["n"]
                        if total >= 4:
                            warnings.append(
                                "o elenco da sessão já tem 4 NPCs secundários; "
                                "o personagem entrou só no elenco da história"
                            )
                        else:
                            pos = conn.execute(
                                "SELECT COALESCE(MAX(position), -1) + 1 AS p"
                                " FROM session_cast WHERE session_id=?",
                                (session_id,),
                            ).fetchone()["p"]
                            conn.execute(
                                "INSERT OR IGNORE INTO session_cast"
                                " (session_id, character_id, position, created_at)"
                                " VALUES (?,?,?,?)",
                                (session_id, cid, pos, now),
                            )
        if not story_id and not session_id:
            warnings.append(
                "nenhuma história ou sessão ativa encontrada; personagem criado sem vínculo"
            )
    else:
        if session_id:
            conn.execute(
                "UPDATE sessions SET protagonist_id=? WHERE id=?",
                (cid, session_id),
            )
        else:
            warnings.append(
                "nenhuma sessão ativa encontrada; protagonista criado, mas não "
                "vinculado a uma sessão"
            )
    conn.commit()

    if role == "protagonist":
        msg = (
            f"{draft['name']} agora é o protagonista da sessão #{session_id} (id {cid})"
            if session_id
            else f"protagonista {draft['name']} criado (id {cid})"
        )
    else:
        dest = []
        if story_id:
            dest.append(f"história #{story_id}")
        if session_id:
            dest.append(f"sessão #{session_id}")
        msg = f"{draft['name']} entrou como NPC em " + (
            " e ".join(dest) if dest else "nenhum alvo"
        ) + f" (id {cid})"
    return {
        "message": msg,
        "id": cid,
        "character_id": cid,
        "name": draft["name"],
        "role": role,
        "story_id": story_id,
        "session_id": session_id,
        "reused": reused,
        "warnings": warnings,
    }


def _apply_one(conn, name, args):
    now = time.time()
    if name == "convert_kagesekai_character":
        return _apply_kagesekai_conversion(conn, args)
    if name == "create_character":
        fields = [
            "kind", "name", "avatar", "tagline", "description_public", "persona",
            "greeting", "appearance", "personality", "backstory", "speech_style",
            "likes", "dislikes", "fears", "relationship", "secrets",
            "example_dialogue", "tags", "world_id", "model", "voice",
            "visual_prompt", "art_seed", "visual_style",
        ]
        kind = args.get("kind") if args.get("kind") in ("npc", "protagonist") else "npc"
        values = {
            "kind": kind,
            "name": str(args.get("name") or "NPC")[:120],
            "avatar": str(args.get("avatar") or ""),
            "tagline": str(args.get("tagline") or ""),
            "description_public": str(args.get("description_public") or ""),
            "persona": str(args.get("persona") or ""),
            "greeting": str(args.get("greeting") or ""),
            "appearance": str(args.get("appearance") or ""),
            "personality": str(args.get("personality") or ""),
            "backstory": str(args.get("backstory") or ""),
            "speech_style": str(args.get("speech_style") or ""),
            "likes": str(args.get("likes") or ""),
            "dislikes": str(args.get("dislikes") or ""),
            "fears": str(args.get("fears") or ""),
            "relationship": str(args.get("relationship") or ""),
            "secrets": str(args.get("secrets") or ""),
            "example_dialogue": str(args.get("example_dialogue") or ""),
            "tags": json.dumps(args.get("tags") or [], ensure_ascii=False),
            "world_id": args.get("world_id"),
            "model": str(args.get("model") or ""),
            "voice": str(args.get("voice") or ""),
            "visual_prompt": str(args.get("visual_prompt") or ""),
            "art_seed": int(args.get("art_seed") or 0),
            "visual_style": str(args.get("visual_style") or "anime"),
        }
        marks = ",".join("?" for _ in fields) + ",?,?,?,?,?"
        cur = conn.execute(
            f"INSERT INTO characters ({','.join(fields)}, attributes, skills, portraits, archived, created_at)"
            f" VALUES ({marks})",
            (
                *[values[k] for k in fields],
                json.dumps(args.get("attributes") or {}, ensure_ascii=False),
                json.dumps(args.get("skills") or {}, ensure_ascii=False),
                "{}",
                0,
                now,
            ),
        )
        conn.commit()
        return {"message": f"personagem criado (id {cur.lastrowid})", "id": cur.lastrowid}

    if name == "update_character":
        cid = int(args.get("character_id") or 0)
        if cid <= 0:
            raise ValueError("character_id ausente na proposta")
        row = conn.execute("SELECT * FROM characters WHERE id=?", (cid,)).fetchone()
        if not row:
            raise ValueError(f"personagem {cid} nao encontrado")
        allowed = set(_CHAR_PROPS)
        sets = []
        vals = []
        old = dict(row)
        for key, val in args.items():
            if key in ("character_id", "avatar", "model", "art_seed", "visual_style"):
                continue
            if key not in allowed:
                continue
            if key in ("tags", "attributes", "skills"):
                vals.append(json.dumps(val or ([] if key == "tags" else {}), ensure_ascii=False))
            else:
                vals.append(val)
            sets.append(f"{key}=?")
        if not sets:
            return {"message": "nada para alterar"}
        conn.execute(f"UPDATE characters SET {', '.join(sets)} WHERE id=?", (*vals, cid))
        if any(k in args for k in ("name", "appearance", "tags", "world_id")):
            conn.execute("UPDATE characters SET portraits='{}' WHERE id=?", (cid,))
        conn.commit()
        return {"message": f"personagem {cid} atualizado", "id": cid}

    if name == "create_story":
        fields = [
            "world_id", "title", "description", "rating", "tags", "cover",
            "opening", "cast_ids", "cast_map", "default_character_id",
            "visibility", "synopsis",
        ]
        vals = {
            "world_id": args.get("world_id"),
            "title": str(args.get("title") or "Nova história")[:160],
            "description": str(args.get("description") or ""),
            "rating": str(args.get("rating") or "sfw"),
            "tags": json.dumps(args.get("tags") or [], ensure_ascii=False),
            "cover": str(args.get("cover") or ""),
            "opening": str(args.get("opening") or ""),
            "cast_ids": json.dumps([int(x) for x in (args.get("cast_ids") or [])]),
            "cast_map": "{}",
            "default_character_id": args.get("default_character_id"),
            "visibility": str(args.get("visibility") or "private"),
            "synopsis": str(args.get("synopsis") or ""),
        }
        marks = ",".join("?" for _ in fields) + ",?,?,?,?,?"
        cur = conn.execute(
            f"INSERT INTO stories ({','.join(fields)}, archived, review_state, plays, likes, created_at)"
            f" VALUES ({marks})",
            (
                *[vals[k] for k in fields],
                0,
                "draft",
                0,
                0,
                now,
            ),
        )
        sid = cur.lastrowid
        narrative = args.get("narrative")
        if isinstance(narrative, dict) and narrative:
            conn.execute(
                "UPDATE stories SET narrative=? WHERE id=?",
                (json.dumps(narrative, ensure_ascii=False), sid),
            )
        conn.commit()
        return {"message": f"historia criada (id {sid})", "id": sid}

    if name == "update_story":
        sid = int(args.get("story_id") or 0)
        if sid <= 0:
            raise ValueError("story_id ausente na proposta")
        row = conn.execute("SELECT * FROM stories WHERE id=?", (sid,)).fetchone()
        if not row:
            raise ValueError(f"historia {sid} nao encontrada")
        old = dict(row)
        sets = []
        vals = []
        for key, val in args.items():
            if key == "story_id" or val is None:
                continue
            if key == "narrative":
                try:
                    current = json.loads(old.get("narrative") or "{}")
                except Exception:
                    current = {}
                if not isinstance(current, dict):
                    current = {}
                if isinstance(val, dict):
                    current.update(val)
                sets.append("narrative=?")
                vals.append(json.dumps(current, ensure_ascii=False))
            elif key in ("tags", "cast_ids", "cast_map"):
                sets.append(f"{key}=?")
                vals.append(json.dumps(val or ({} if key == "cast_map" else []), ensure_ascii=False))
            elif key in (
                "world_id", "title", "description", "rating", "cover", "opening",
                "default_character_id", "visibility", "synopsis",
            ):
                sets.append(f"{key}=?")
                vals.append(val)
        if not sets:
            return {"message": "nada para alterar"}
        conn.execute(f"UPDATE stories SET {', '.join(sets)} WHERE id=?", (*vals, sid))
        conn.commit()
        return {"message": f"historia {sid} atualizada", "id": sid}

    if name == "update_session_title":
        sid = int(args.get("session_id") or 0)
        cur = conn.execute(
            "UPDATE sessions SET title=? WHERE id=?",
            (str(args.get("title") or "")[:120], sid),
        )
        if not cur.rowcount:
            raise ValueError(f"sessao {sid} nao encontrada")
        conn.commit()
        return {"message": f"sessao {sid} renomeada"}

    if name == "update_message":
        mid = int(args.get("message_id") or 0)
        cur = conn.execute(
            "UPDATE messages SET content=? WHERE id=?",
            (str(args.get("content") or ""), mid),
        )
        if not cur.rowcount:
            raise ValueError(f"mensagem {mid} nao encontrada")
        conn.commit()
        return {"message": f"mensagem {mid} atualizada"}

    if name == "delete_message":
        mid = int(args.get("message_id") or 0)
        cur = conn.execute("DELETE FROM messages WHERE id=?", (mid,))
        if not cur.rowcount:
            raise ValueError(f"mensagem {mid} nao encontrada")
        conn.commit()
        return {"message": f"mensagem {mid} apagada"}

    if name == "create_world":
        cur = conn.execute(
            "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
            (str(args.get("name") or "Mundo")[:120], str(args.get("description") or ""), now),
        )
        conn.commit()
        return {"message": f"mundo criado (id {cur.lastrowid})", "id": cur.lastrowid}

    if name == "update_world":
        wid = int(args.get("world_id") or 0)
        sets = []
        vals = []
        for key in ("name", "description"):
            if args.get(key) is not None:
                sets.append(f"{key}=?")
                vals.append(str(args[key]))
        if not sets:
            return {"message": "nada para alterar"}
        cur = conn.execute(f"UPDATE worlds SET {', '.join(sets)} WHERE id=?", (*vals, wid))
        if not cur.rowcount:
            raise ValueError(f"mundo {wid} nao encontrado")
        conn.commit()
        return {"message": f"mundo {wid} atualizado"}

    if name == "add_world_fact":
        wid = int(args.get("world_id") or 0)
        if not conn.execute("SELECT id FROM worlds WHERE id=?", (wid,)).fetchone():
            raise ValueError(f"mundo {wid} nao encontrado")
        cur = conn.execute(
            "INSERT INTO world_facts (world_id, text, keys, created_at) VALUES (?,?,?,?)",
            (wid, str(args.get("text") or ""), str(args.get("keys") or ""), now),
        )
        conn.commit()
        return {"message": f"fato criado (id {cur.lastrowid})", "id": cur.lastrowid}

    if name == "update_world_fact":
        fid = int(args.get("fact_id") or 0)
        sets = []
        vals = []
        for key in ("text", "keys"):
            if args.get(key) is not None:
                sets.append(f"{key}=?")
                vals.append(str(args[key]))
        if not sets:
            return {"message": "nada para alterar"}
        cur = conn.execute(f"UPDATE world_facts SET {', '.join(sets)} WHERE id=?", (*vals, fid))
        if not cur.rowcount:
            raise ValueError(f"fato {fid} nao encontrado")
        conn.commit()
        return {"message": f"fato {fid} atualizado"}

    if name == "delete_world_fact":
        fid = int(args.get("fact_id") or 0)
        cur = conn.execute("DELETE FROM world_facts WHERE id=?", (fid,))
        if not cur.rowcount:
            raise ValueError(f"fato {fid} nao encontrado")
        conn.commit()
        return {"message": f"fato {fid} removido"}

    if name == "create_place":
        cur = conn.execute(
            "INSERT INTO places (world_id, name, kind, description, atmosphere, rules, tags, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                args.get("world_id"),
                str(args.get("name") or "Ambiente")[:120],
                str(args.get("kind") or "ambiente"),
                str(args.get("description") or ""),
                str(args.get("atmosphere") or ""),
                str(args.get("rules") or ""),
                json.dumps(args.get("tags") or [], ensure_ascii=False),
                now,
            ),
        )
        conn.commit()
        return {"message": f"ambiente criado (id {cur.lastrowid})", "id": cur.lastrowid}

    if name == "update_place":
        pid = int(args.get("place_id") or 0)
        sets = []
        vals = []
        for key in ("world_id", "name", "kind", "description", "atmosphere", "rules", "tags"):
            if args.get(key) is None:
                continue
            sets.append(f"{key}=?")
            vals.append(
                json.dumps(args[key], ensure_ascii=False) if key == "tags" else args[key]
            )
        if not sets:
            return {"message": "nada para alterar"}
        cur = conn.execute(f"UPDATE places SET {', '.join(sets)} WHERE id=?", (*vals, pid))
        if not cur.rowcount:
            raise ValueError(f"ambiente {pid} nao encontrado")
        conn.commit()
        return {"message": f"ambiente {pid} atualizado"}

    raise ValueError(f"ferramenta de escrita desconhecida: {name}")


def apply_actions(actions):
    conn = _conn()
    results = []
    try:
        for action in actions or []:
            if not isinstance(action, dict):
                results.append({"ok": False, "error": "acao invalida"})
                continue
            name = str(action.get("tool") or "")
            args = action.get("args") if isinstance(action.get("args"), dict) else {}
            if name not in WRITE_TOOLS:
                results.append({"ok": False, "error": f"ferramenta nao permitida: {name}"})
                continue
            try:
                res = _apply_one(conn, name, args)
                results.append({"ok": True, "tool": name, **res})
            except Exception as exc:  # noqa: BLE001
                results.append({"ok": False, "tool": name, "error": str(exc)})
        return {"results": results}
    finally:
        conn.close()


# ── chamada a DeepSeek ──────────────────────────────────────────────────────

async def _deepseek_tool_call(messages):
    key = llm._deepseek_key()
    if not key:
        raise RuntimeError("DeepSeek sem chave configurada")
    payload = {
        "model": llm._deepseek_model(),
        "messages": messages,
        "tools": TOOLS,
        "tool_choice": "auto",
        "temperature": 0.55,
        "max_tokens": 2400,
        "thinking": {"type": "disabled"},
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(
            f"{llm._deepseek_url()}/chat/completions",
            json=payload,
            headers=llm._deepseek_headers(),
        )
        if r.status_code >= 400:
            raise RuntimeError(f"DeepSeek HTTP {r.status_code}: {r.text[:400]}")
        data = r.json()
    if isinstance(data.get("usage"), dict):
        try:
            llm._record_deepseek_usage(usage=data["usage"])
        except Exception:
            pass
    try:
        msg = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("DeepSeek retornou resposta sem choices") from exc
    return msg


_WRITE_REQUIRED = {
    "create_character": ["name"],
    "update_character": ["character_id"],
    "convert_kagesekai_character": ["character_id", "role"],
    "create_story": ["title"],
    "update_story": ["story_id"],
    "update_session_title": ["session_id", "title"],
    "update_message": ["message_id", "content"],
    "delete_message": ["message_id"],
    "create_world": ["name"],
    "update_world": ["world_id"],
    "add_world_fact": ["world_id", "text"],
    "update_world_fact": ["fact_id"],
    "delete_world_fact": ["fact_id"],
    "create_place": ["name"],
    "update_place": ["place_id"],
}

_ID_FIELDS = {
    "character_id",
    "story_id",
    "session_id",
    "message_id",
    "world_id",
    "fact_id",
    "place_id",
}


def _validate_write_args(name, args):
    if not isinstance(args, dict) or not args:
        return "argumentos vazios ou invalidos; chame a ferramenta novamente com os campos obrigatorios"
    for key in _WRITE_REQUIRED.get(name, []):
        if key not in args or args.get(key) is None or str(args.get(key)).strip() == "":
            return f"campo obrigatorio ausente: {key}"
        if key in _ID_FIELDS and name != "convert_kagesekai_character":
            try:
                if int(args[key]) <= 0:
                    return f"{key} invalido: {args[key]}"
            except (TypeError, ValueError):
                return f"{key} invalido: {args[key]}"
    if name == "convert_kagesekai_character":
        role = str(args.get("role") or "").strip()
        if role not in ("npc", "protagonist"):
            return "role deve ser 'npc' (NPC narrativo) ou 'protagonist' (jogador)"
        record, err, _candidates = kagesekai.resolve_character(
            character_id=str(args.get("character_id") or "")
        )
        if not record:
            return f"personagem KAGESEKAI invalido: {err}"
    if name in ("update_character", "update_story", "update_world", "update_place", "update_world_fact"):
        id_key = {
            "update_character": "character_id",
            "update_story": "story_id",
            "update_world": "world_id",
            "update_place": "place_id",
            "update_world_fact": "fact_id",
        }[name]
        if not any(k != id_key and v is not None for k, v in args.items()):
            return "nenhum campo para alterar foi informado"
    return ""


def _chat_row_to_out(row):
    try:
        proposals = json.loads(row["proposals"] or "[]")
    except Exception:
        proposals = []
    if not isinstance(proposals, list):
        proposals = []
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "proposals": proposals,
        "created_at": row["created_at"],
    }


def list_chats(limit=20):
    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT id, title, context_type, context_id, created_at, updated_at "
            "FROM assistant_chats ORDER BY updated_at DESC LIMIT ?",
            (max(1, min(50, int(limit or 20))),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_chat(chat_id):
    conn = _conn()
    try:
        chat = conn.execute(
            "SELECT * FROM assistant_chats WHERE id=?", (int(chat_id),)
        ).fetchone()
        if not chat:
            return None
        rows = conn.execute(
            "SELECT * FROM assistant_messages WHERE chat_id=? ORDER BY id",
            (int(chat_id),),
        ).fetchall()
        out = dict(chat)
        out["messages"] = [_chat_row_to_out(r) for r in rows]
        return out
    finally:
        conn.close()


def delete_chat(chat_id):
    conn = _conn()
    try:
        conn.execute("DELETE FROM assistant_chats WHERE id=?", (int(chat_id),))
        conn.commit()
        return {"deleted": int(chat_id)}
    finally:
        conn.close()


async def chat(message, chat_id=None, context_type="", context_id=None):
    message = (message or "").strip()
    if not message:
        raise ValueError("mensagem vazia")
    conn = _conn()
    try:
        now = time.time()
        if chat_id:
            row = conn.execute(
                "SELECT * FROM assistant_chats WHERE id=?", (int(chat_id),)
            ).fetchone()
            if not row:
                raise ValueError("conversa nao encontrada")
            cid = int(chat_id)
            conn.execute(
                "UPDATE assistant_chats SET updated_at=? WHERE id=?", (now, cid)
            )
        else:
            cur = conn.execute(
                "INSERT INTO assistant_chats (title, context_type, context_id, created_at, updated_at) "
                "VALUES (?,?,?,?,?)",
                (message[:70], context_type or "", context_id, now, now),
            )
            cid = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO assistant_messages (chat_id, role, content, proposals, created_at) "
            "VALUES (?,?,?,?,?)",
            (cid, "user", message, "[]", now),
        )
        conn.commit()
        hist = conn.execute(
            "SELECT role, content FROM assistant_messages WHERE chat_id=? ORDER BY id DESC LIMIT ?",
            (cid, MAX_HISTORY_MESSAGES),
        ).fetchall()
        hist = list(reversed([dict(h) for h in hist]))
    finally:
        conn.close()

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    try:
        ctx_conn = _conn()
        try:
            ctx_note = _runtime_context(ctx_conn, context_type, context_id)
        finally:
            ctx_conn.close()
        if ctx_note:
            messages.append({"role": "system", "content": ctx_note})
    except Exception:  # noqa: BLE001
        pass
    if context_type and context_id:
        hint = {
            "character": f"get_character(character_id={int(context_id)})",
            "story": f"get_story(story_id={int(context_id)})",
            "session": f"get_session(session_id={int(context_id)})",
        }.get(str(context_type), "")
        if hint:
            messages.append(
                {
                    "role": "system",
                    "content": f"Contexto atual escolhido no app: {context_type} #{context_id}. Comece consultando {hint}.",
                }
            )
    for h in hist:
        messages.append({"role": h["role"], "content": h["content"]})

    proposals = []
    reply_parts = []
    try:
        for _ in range(MAX_TOOL_ROUNDS):
            msg = await _deepseek_tool_call(messages)
            content = str(msg.get("content") or "").strip()
            tool_calls = msg.get("tool_calls") or []
            if content:
                reply_parts.append(content)
            if not tool_calls:
                break
            assistant_msg = {"role": "assistant", "content": content}
            assistant_msg["tool_calls"] = tool_calls
            messages.append(assistant_msg)
            for call in tool_calls:
                fn = call.get("function") or {}
                name = str(fn.get("name") or "")
                raw_args = fn.get("arguments") or "{}"
                parse_error = ""
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except Exception as exc:  # noqa: BLE001
                    args = {}
                    parse_error = f"JSON invalido nos argumentos: {exc}"
                if not isinstance(args, dict):
                    args = {}
                    parse_error = parse_error or "argumentos nao sao um objeto"
                if name in WRITE_TOOLS:
                    err = parse_error or _validate_write_args(name, args)
                    if err:
                        print(
                            f"[assistant] proposta descartada {name}: {err} args={str(raw_args)[:200]}",
                            flush=True,
                        )
                        result = {
                            "ok": False,
                            "error": err,
                            "hint": "Refaca a chamada desta ferramenta com os argumentos completos.",
                        }
                    else:
                        pconn = _conn()
                        try:
                            proposal = _make_proposal(
                                pconn,
                                name,
                                args,
                                context_type=context_type,
                                context_id=context_id,
                            )
                        except Exception as exc:  # noqa: BLE001
                            result = {
                                "ok": False,
                                "error": str(exc),
                                "hint": "Corrija os argumentos e chame a ferramenta novamente.",
                            }
                        else:
                            proposals.append(proposal)
                            result = {
                                "ok": True,
                                "proposed": True,
                                "proposal_id": proposal["id"],
                                "message": "Alteracao proposta ao usuario; aguardando Aplicar/Descartar no app.",
                            }
                        finally:
                            pconn.close()
                elif name in READ_DISPATCH:
                    try:
                        result = READ_DISPATCH[name](args)
                    except Exception as exc:  # noqa: BLE001
                        result = {"error": str(exc)}
                else:
                    result = {"error": f"ferramenta desconhecida: {name}"}
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id") or "",
                        "name": name,
                        "content": json.dumps(result, ensure_ascii=False)[:20000],
                    }
                )
        reply = "\n\n".join(p for p in reply_parts if p).strip()
        # Remove preambulos em ingles que o modelo as vezes solta antes das tools.
        paragraphs = [p for p in reply.split("\n\n") if p.strip()]
        while paragraphs and re.match(
            r"^(i'?ll|i will|let me|i need|i'?m going|first,? i|i should|i can)",
            paragraphs[0].strip(),
            re.I,
        ):
            paragraphs.pop(0)
        reply = "\n\n".join(paragraphs).strip()
        if not reply:
            if proposals:
                reply = (
                    f"Preparei {len(proposals)} proposta(s) de alteração. "
                    "Confira os cartões abaixo e toque em Aplicar ou Descartar."
                )
            else:
                reply = "Pronto. Me diga o próximo passo."
    except Exception as exc:  # noqa: BLE001
        reply = f"Tive um problema ao consultar a DeepSeek: {exc}"
        proposals = []

    conn = _conn()
    try:
        conn.execute(
            "INSERT INTO assistant_messages (chat_id, role, content, proposals, created_at) "
            "VALUES (?,?,?,?,?)",
            (cid, "assistant", reply, json.dumps(proposals, ensure_ascii=False), time.time()),
        )
        conn.execute(
            "UPDATE assistant_chats SET updated_at=? WHERE id=?", (time.time(), cid)
        )
        conn.commit()
    finally:
        conn.close()
    return {"chat_id": cid, "reply": reply, "proposals": proposals}
