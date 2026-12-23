"""Catálogo local de personagens do KAGESEKAI e conversão de ficha.

O catálogo fica em ``seeds/kagesekai/characters.json`` (saída do MCP
``get_my_character`` indexada por ``characterId``). A Luxile lê esse catálogo
para propor converter um personagem do KAGESEKAI em NPC narrativo ou em
protagonista jogável dentro de uma história/sessão do Luminus.
"""

from __future__ import annotations

import html
import json
import os
import re
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CATALOG_PATH = os.path.join(BASE, "seeds", "kagesekai", "characters.json")

_CACHE = {"path": "", "mtime": 0.0, "data": {}}


# ── texto (mesmas regras do seed_kagesekai) ─────────────────────────────────

def strip_html(text: str) -> str:
    text = (text or "").replace("</p>", "\n\n").replace("<br>", "\n").replace("<br/>", "\n")
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text)


def clean_plain(text: str) -> str:
    text = strip_html(text or "")
    text = text.replace("{{user}}", "você").replace("{{User}}", "Você")
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_prompt(text: str) -> str:
    text = strip_html(text or "")
    text = text.replace("{{user}}", "você").replace("{{User}}", "Você")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


_HEAD_RE = re.compile(r"^\s*(?:#{1,4}\s+(.+?)\s*|\*\*([^*]{2,95}?)\*\*\s*)$")


def split_sections(text: str):
    sections = []
    title = "_intro"
    buf = []
    for line in (text or "").splitlines():
        m = _HEAD_RE.match(line)
        if m:
            heading = (m.group(1) or m.group(2) or "").strip()
            if heading and len(heading) <= 95:
                body = "\n".join(buf).strip()
                if body:
                    sections.append((title, body))
                title = heading
                buf = []
                continue
        buf.append(line)
    body = "\n".join(buf).strip()
    if body:
        sections.append((title, body))
    return sections


def pick_first(text: str, keywords, exclude=()) -> str:
    for title, body in split_sections(text):
        low = title.lower()
        if any(ex in low for ex in exclude):
            continue
        if any(k in low for k in keywords):
            return body.strip()
    return ""


# ── catálogo ────────────────────────────────────────────────────────────────

def _norm(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text).strip().lower()


def load_catalog(path: str | None = None) -> dict:
    path = path or CATALOG_PATH
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    if _CACHE["path"] == path and _CACHE["mtime"] == mtime:
        return _CACHE["data"]
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:  # noqa: BLE001
        data = {}
    if isinstance(data, list):
        converted = {}
        for idx, item in enumerate(data):
            if isinstance(item, dict):
                key = str(item.get("characterId") or item.get("id") or idx)
                converted[key] = item
        data = converted
    if not isinstance(data, dict):
        data = {}
    _CACHE.update(path=path, mtime=mtime, data=data)
    return data


def _clip(value, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _char_id(record: dict, fallback: str = "") -> str:
    return str(record.get("characterId") or record.get("id") or fallback or "")


def list_characters(query: str = "", limit: int = 40, path: str | None = None) -> list[dict]:
    data = load_catalog(path)
    q = _norm(query)
    out = []
    for cid, record in data.items():
        if not isinstance(record, dict):
            continue
        name = str(record.get("name") or "Sem nome")
        summary = clean_plain(record.get("summary") or "")
        tags = record.get("tags") if isinstance(record.get("tags"), list) else []
        haystack = _norm(" ".join([name, summary, " ".join(map(str, tags))]))
        if q and q not in haystack:
            continue
        out.append(
            {
                "character_id": _char_id(record, cid),
                "name": name,
                "summary": _clip(summary, 220),
                "tags": [str(t) for t in tags][:8],
                "rating": record.get("contentRating") or "sfw",
                "nsfw": bool(record.get("nsfw")),
                "visibility": record.get("visibility") or "",
                "status": record.get("status") or "",
                "updated_at": record.get("updatedAt") or "",
            }
        )
    out.sort(key=lambda item: _norm(item["name"]))
    limit = max(1, min(80, int(limit or 40)))
    return out[:limit]


def resolve_character(character_id: str = "", name: str = "", path: str | None = None):
    """Resolve um personagem do catálogo por id ou nome.

    Retorna ``(record, error, candidates)``. Quando o nome é ambíguo devolve
    candidatos compactos para a Luxile escolher pelo id.
    """
    data = load_catalog(path)
    cid = str(character_id or "").strip()
    if cid:
        if cid in data and isinstance(data[cid], dict):
            return data[cid], "", []
        # Tolera que a Luxile passe o nome no campo character_id.
        name = name or cid
    query = _norm(name)
    if not query:
        return None, "informe character_id ou name do personagem KAGESEKAI", []
    records = [r for r in data.values() if isinstance(r, dict)]
    exact = [r for r in records if _norm(r.get("name")) == query]
    if len(exact) == 1:
        return exact[0], "", []
    if len(exact) > 1:
        candidates = [
            {
                "character_id": _char_id(r),
                "name": r.get("name") or "",
                "summary": _clip(clean_plain(r.get("summary") or ""), 120),
            }
            for r in exact
        ]
        return (
            None,
            "nome ambiguo no KAGESEKAI; escolha um character_id",
            candidates,
        )
    partial = [r for r in records if query in _norm(r.get("name"))]
    if len(partial) == 1:
        return partial[0], "", []
    if partial:
        candidates = [
            {
                "character_id": _char_id(r),
                "name": r.get("name") or "",
                "summary": _clip(clean_plain(r.get("summary") or ""), 120),
            }
            for r in partial[:10]
        ]
        return None, "nome nao encontrado exatamente; veja candidatos", candidates
    return None, f"personagem KAGESEKAI nao encontrado: {name or cid}", []


def profile(record: dict) -> dict:
    """Ficha resumida para leitura pela Luxile (sem campos gigantes)."""
    tags = record.get("tags") if isinstance(record.get("tags"), list) else []
    return {
        "character_id": _char_id(record),
        "name": record.get("name") or "Sem nome",
        "summary": _clip(clean_plain(record.get("summary") or ""), 700),
        "description": clean_prompt(record.get("description") or "")[:5000],
        "prompt_description": clean_prompt(record.get("promptDescription") or "")[:9000],
        "example_dialogue": clean_prompt(record.get("exampleDialogue") or "")[:3000],
        "tags": [str(t) for t in tags][:20],
        "rating": record.get("contentRating") or "sfw",
        "nsfw": bool(record.get("nsfw")),
        "language": record.get("language") or "",
        "visibility": record.get("visibility") or "",
        "status": record.get("status") or "",
        "cover": record.get("cover") or "",
        "updated_at": record.get("updatedAt") or "",
    }


# ── conversão para ficha do Luminus ─────────────────────────────────────────

def to_luminus_draft(record: dict) -> dict:
    """Converte a ficha do KAGESEKAI nos campos de ``characters`` do Luminus.

    É a conversão automática (fallback): a Luxile pode sobrescrever qualquer
    campo adaptando ao mundo/tom da história antes de aplicar a proposta.
    """
    name = str(record.get("name") or "NPC")[:120]
    summary = clean_plain(record.get("summary") or "")
    desc = record.get("description") or ""
    prompt = record.get("promptDescription") or desc

    appearance = (
        pick_first(prompt, ["aparência", "aparencia"])
        or pick_first(desc, ["aparência", "aparencia"])
        or clean_plain(desc)[:1600]
        or clean_plain(summary)[:1600]
    )
    personality = (
        pick_first(prompt, ["personalidade"])
        or pick_first(desc, ["personalidade"])
        or pick_first(prompt, ["como ela é", "como ela e", "como ele é", "como ele e"])
        or clean_plain(summary)[:1600]
    )
    backstory = (
        pick_first(prompt, ["passado", "história", "historia", "quem ela foi", "quem ele foi"], exclude=["segredo"])
        or pick_first(desc, ["passado", "história", "historia", "quem ela foi", "quem ele foi"])
        or ""
    )
    speech = (
        pick_first(prompt, ["fala", "como ele fala", "como ela fala", "voz"], exclude=["exemplo", "exemplos"])
        or pick_first(desc, ["fala", "como ele fala", "como ela fala", "voz"], exclude=["exemplo", "exemplos"])
        or ""
    )
    relationship = (
        pick_first(prompt, ["relações", "relacoes", "relação", "relacao"])
        or pick_first(desc, ["relações", "relacoes", "na história", "na historia"])
        or ""
    )
    secret_kw = [
        "segredo", "segredos", "o que quer", "o que ela quer", "o que ele quer",
        "compreensão", "contador", "na história: quando", "rota", "como jogar",
        "fios", "tutela", "alforria", "arcos", "arcas", "gatilho",
    ]
    secret_parts = []
    for title, body in split_sections(prompt):
        low = title.lower()
        if any(k in low for k in secret_kw):
            secret_parts.append(f"{title}:\n{body}")
    secrets = "\n\n".join(secret_parts).strip()
    if not secrets:
        secrets = clean_prompt(prompt)[:6000]
    example = record.get("exampleDialogue") or ""
    if not example:
        example = pick_first(prompt, ["falas de exemplo", "frases", "exemplo de diálogo", "exemplo de dialogo"])
    likes = pick_first(prompt, ["gosta", "gostos"]) or ""
    dislikes = pick_first(prompt, ["não gosta", "nao gosta", "desgosta", "odeia", "detesta"]) or ""
    fears = pick_first(prompt, ["teme", "medo", "fobia", "pavor"]) or ""

    raw_tags = record.get("tags") if isinstance(record.get("tags"), list) else []
    tags = []
    for tag in raw_tags:
        text = str(tag).strip()
        if text and text not in tags:
            tags.append(text)
    if not tags:
        tags = ["kagesekai"]
    cover = str(record.get("cover") or "").strip()
    avatar = cover if cover.startswith(("http://", "https://", "/")) else ""

    return {
        "kind": "npc",
        "name": name,
        "avatar": avatar,
        "tagline": _clip(summary, 600),
        "description_public": summary,
        "persona": "",
        "greeting": (clean_plain(desc)[:700] or clean_plain(summary)[:700]),
        "appearance": clean_plain(appearance)[:5000],
        "personality": clean_plain(personality)[:5000],
        "backstory": clean_plain(backstory)[:5000],
        "speech_style": clean_plain(speech)[:3000],
        "likes": clean_plain(likes)[:600],
        "dislikes": clean_plain(dislikes)[:600],
        "fears": clean_plain(fears)[:600],
        "relationship": clean_plain(relationship)[:2000],
        "secrets": clean_prompt(secrets)[:12000],
        "example_dialogue": clean_plain(example)[:4000],
        "tags": tags,
        "world_id": None,
        "model": "",
        "voice": "",
        "visual_prompt": "",
        "art_seed": 0,
        "visual_style": "anime",
        "attributes": {},
        "skills": {},
    }
