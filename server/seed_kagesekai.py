#!/usr/bin/env python3
"""Transfere as storylines do KAGESEKAI para o Luminus (substitui as narrativas).

Uso:
    .venv/bin/python seed_kagesekai.py --db data.db
    .venv/bin/python seed_kagesekai.py --db data.dev.db
    .venv/bin/python seed_kagesekai.py --db /tmp/test.db --no-art

Lê:
    seeds/kagesekai/storylines.json  (saida de get_my_storyline para cada historia)
    seeds/kagesekai/characters.json  (saida de get_my_character de todo o elenco)
    seeds/jardim_dos_prazeres.json   (versao curada do Jardim ja sincronizada)

Faz backup do banco antes de apagar, limpa as tabelas de narrativa e importa
mundo, personagens, historia, lore e lugares das 5 storylines.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import time
import urllib.request

from PIL import Image

import db

HERE = os.path.dirname(os.path.abspath(__file__))
ART_DIR = os.path.join(HERE, "art")
SEEDS = os.path.join(HERE, "seeds")
KS_DIR = os.path.join(SEEDS, "kagesekai")
STORYLINES = os.path.join(KS_DIR, "storylines.json")
CHARACTERS = os.path.join(KS_DIR, "characters.json")
JARDIM_SEED = os.path.join(SEEDS, "jardim_dos_prazeres.json")

# Ordem de exibicao/importacao.
STORY_ORDER = [
    "6b1eac7413b8c7fdfe64d833",  # Fios do destino
    "6b2888ae21795cc74067f179",  # As Flores do Jardim dos Prazeres
    "6b286dde23b7da484f11825e",  # As Flores da Casa Íris
    "6b230fb4ee95adc313e42008",  # Fios contratuais
    "6b21d592ffd3e1fc369fb7f0",  # Fios da terra
]

NARRATIVE_TABLES = [
    "session_cast",
    "messages",
    "message_states",
    "message_vectors",
    "chapters",
    "threads",
    "entity_facts",
    "commitment_checks",
    "world_voices",
    "session_events",
    "consistency_checks",
    "chat_requests",
    "sessions",
    "world_facts",
    "places",
    "stories",
    "characters",
    "worlds",
    "personas",
    "fts_meta",
]


# ------------------------------------------------------------------ texto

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


def pick_sections(text: str, keywords, exclude=()):
    out = []
    for title, body in split_sections(text):
        low = title.lower()
        if any(ex in low for ex in exclude):
            continue
        if any(k in low for k in keywords):
            out.append(body)
    return "\n\n".join(out).strip()


def pick_first(text: str, keywords, exclude=()):
    for title, body in split_sections(text):
        low = title.lower()
        if any(ex in low for ex in exclude):
            continue
        if any(k in low for k in keywords):
            return body.strip()
    return ""


def first_sentences(text: str, limit: int = 2, max_chars: int = 320) -> str:
    clean = re.sub(r"\s+", " ", clean_plain(text))
    if not clean:
        return ""
    parts = re.split(r"(?<=[.!?])\s+", clean)
    out = " ".join(parts[:limit]).strip()
    return (out[:max_chars].rstrip() + "…") if len(out) > max_chars else out


def rating_for(story: dict) -> str:
    raw = str(story.get("contentRating") or "").strip().lower()
    if raw == "18+":
        return "18+"
    if raw in ("m17", "17+", "16+"):
        return "m17"
    return "sfw"


# ------------------------------------------------------------------ arte

def download_art(url: str, filename: str) -> str:
    """Baixa webp/png/jpg do KAGESEKAI e converte para jpg em art/."""
    if not url:
        return ""
    os.makedirs(ART_DIR, exist_ok=True)
    dest_name = filename if filename.lower().endswith(".jpg") else filename + ".jpg"
    dest = os.path.join(ART_DIR, dest_name)
    if os.path.exists(dest) and os.path.getsize(dest) > 1000:
        return "/art/" + dest_name
    tmp = os.path.join("/tmp/opencode", "dl_" + dest_name.replace("/", "_") + ".img")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=40) as resp:
            data = resp.read()
        os.makedirs(os.path.dirname(tmp), exist_ok=True)
        with open(tmp, "wb") as fh:
            fh.write(data)
        im = Image.open(tmp).convert("RGB")
        im.save(dest, "JPEG", quality=88, optimize=True)
        try:
            os.remove(tmp)
        except OSError:
            pass
        return "/art/" + dest_name
    except Exception as exc:  # noqa: BLE001
        print(f"[art] falhou {filename}: {exc}")
        return ""


# ------------------------------------------------------------------ banco

def wipe_narratives(conn):
    for table in NARRATIVE_TABLES:
        try:
            conn.execute(f"DELETE FROM {table}")
        except Exception as exc:  # noqa: BLE001
            print(f"[wipe] {table}: {exc}")
    conn.commit()


def insert_world(conn, name, description, now):
    return conn.execute(
        "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
        (name, description, now),
    ).lastrowid


def insert_character(conn, world_id, data, now):
    fields = [
        "kind", "name", "avatar", "tagline", "description_public", "persona",
        "greeting", "appearance", "personality", "backstory", "speech_style",
        "likes", "dislikes", "fears", "relationship", "secrets",
        "example_dialogue", "tags", "world_id", "created_at", "visual_prompt",
    ]
    values = [
        data.get("kind", "npc"),
        data.get("name", "NPC"),
        data.get("avatar", ""),
        data.get("tagline", ""),
        data.get("description_public", data.get("tagline", "")),
        data.get("persona", ""),
        data.get("greeting", ""),
        data.get("appearance", ""),
        data.get("personality", ""),
        data.get("backstory", ""),
        data.get("speech_style", ""),
        data.get("likes", ""),
        data.get("dislikes", ""),
        data.get("fears", ""),
        data.get("relationship", ""),
        data.get("secrets", ""),
        data.get("example_dialogue", ""),
        data.get("tags", ""),
        world_id,
        now,
        data.get("visual_prompt", ""),
    ]
    marks = ",".join("?" for _ in fields)
    return conn.execute(
        f"INSERT INTO characters ({','.join(fields)}) VALUES ({marks})",
        values,
    ).lastrowid


def insert_story(conn, world_id, story, cast_ids, cast_map, narrative, now):
    cols = [
        "world_id", "title", "description", "rating", "tags", "cover",
        "opening", "cast_ids", "cast_map", "default_character_id", "archived",
        "created_at", "visibility", "review_state", "synopsis", "plays",
        "likes", "narrative",
    ]
    vals = [
        world_id,
        story["title"],
        story.get("description", ""),
        story.get("rating", "sfw"),
        json.dumps(story.get("tags", []), ensure_ascii=False),
        story.get("cover", ""),
        story.get("opening", ""),
        json.dumps(cast_ids),
        json.dumps(cast_map, ensure_ascii=False),
        cast_ids[0] if cast_ids else None,
        0,
        now,
        story.get("visibility", "private"),
        story.get("review_state", "draft"),
        story.get("synopsis", ""),
        0,
        0,
        json.dumps(narrative, ensure_ascii=False),
    ]
    marks = ",".join("?" for _ in cols)
    return conn.execute(
        f"INSERT INTO stories ({','.join(cols)}) VALUES ({marks})",
        vals,
    ).lastrowid


def insert_lore(conn, world_id, lore, now):
    n = 0
    for item in lore or []:
        text = (item.get("text") or "").strip()
        if not text:
            continue
        keys = (item.get("keys") or "").strip()
        conn.execute(
            "INSERT INTO world_facts (world_id, text, keys, created_at) VALUES (?,?,?,?)",
            (world_id, text, keys, now),
        )
        n += 1
    return n


def insert_place(conn, world_id, place, now):
    tags = place.get("tags") or []
    conn.execute(
        "INSERT INTO places (world_id, name, kind, description, atmosphere, rules, tags, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (
            world_id,
            place.get("name", "Ambiente"),
            place.get("kind", "ambiente"),
            place.get("description", ""),
            place.get("atmosphere", ""),
            place.get("rules", ""),
            json.dumps(tags, ensure_ascii=False),
            now,
        ),
    )


# ------------------------------------------------------------------ conversao KAGESEKAI

def char_to_luminus(c: dict, avatar: str) -> dict:
    name = c.get("name") or "NPC"
    summary = c.get("summary") or ""
    desc = c.get("description") or ""
    prompt = c.get("promptDescription") or desc
    combined = prompt
    public = desc

    appearance = (
        pick_first(prompt, ["aparência", "aparencia"])
        or pick_first(desc, ["aparência", "aparencia"])
        or clean_plain(desc)[:1200]
    )
    personality = (
        pick_first(prompt, ["personalidade"])
        or pick_first(desc, ["personalidade"])
        or pick_first(prompt, ["como ela é", "como ela e", "como ele é", "como ele e"])
        or clean_plain(desc)[:1200]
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
    example = c.get("exampleDialogue") or ""
    if not example:
        example = pick_first(prompt, ["falas de exemplo", "frases", "exemplo de diálogo", "exemplo de dialogo"])
        example = clean_prompt(example)
    likes = pick_first(prompt, ["gosta", "gostos"]) or ""
    dislikes = pick_first(prompt, ["não gosta", "nao gosta", "desgosta", "odeia", "detesta"]) or ""
    fears = pick_first(prompt, ["teme", "medo", "fobia", "pavor"]) or ""
    tags = c.get("tags") or []
    tag_text = ",".join(str(t) for t in tags) if isinstance(tags, list) else str(tags)
    greeting_source = clean_plain(desc or summary)
    greeting = greeting_source[:700].strip()
    return {
        "kind": "npc",
        "name": name,
        "avatar": avatar,
        "tagline": summary[:600],
        "description_public": summary,
        "persona": "",
        "greeting": greeting,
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
        "tags": tag_text[:500],
        "visual_prompt": "",
    }


def build_rules(story: dict) -> list[str]:
    rules = []
    guide = clean_prompt(story.get("promptGuideline") or "")
    reminder = clean_prompt(story.get("reminder") or "")
    ai_out = clean_prompt(story.get("aiOutputReminder") or "")
    if guide:
        rules.append("Guia de estilo e condução (KAGESEKAI):\n" + guide)
    if reminder:
        rules.append("Lembretes fixos da história:\n" + reminder)
    if ai_out:
        rules.append("Formato de saída:\n" + ai_out)
    stat_schema = story.get("statSchema") or []
    if stat_schema:
        lines = []
        for item in stat_schema:
            name = item.get("name") or "Contador"
            default = item.get("defaultValue")
            typ = item.get("type") or "number"
            lo, hi = item.get("min"), item.get("max")
            desc = clean_prompt(item.get("description") or "")
            instr = clean_prompt(item.get("instruction") or "")
            lines.append(
                f"- {name} ({typ}, começa em {default}, {lo}–{hi}): {desc} {instr}"
            )
        rules.append(
            "Ficha e contadores (manter no comportamento; nunca mostrar números na prosa):\n"
            + "\n".join(lines)
        )
    plot = clean_prompt(story.get("promptPlot") or "")
    if plot:
        rules.append("Enredo completo e segredos (KAGESEKAI promptPlot):\n" + plot)
    if not rules:
        rules.append("Conduza a história com coerência, consequências reais e escolhas do jogador.")
    return rules


def build_arcs(story: dict) -> list[dict]:
    plot = clean_prompt(story.get("promptPlot") or "")
    # Capitulos no formato "**1. Titulo.** texto..."
    matches = list(re.finditer(
        r"(?m)^\s*\*\*(\d+)\.\s*([^*\n]{2,120}?)\.\*\*\s*(.+?)(?=(?:\n\s*\*\*\d+\.)|(?:\n## )|\Z)",
        plot,
        re.S,
    ))
    if matches:
        chapters = []
        for m in matches:
            n = int(m.group(1))
            title = m.group(2).strip()
            body = re.sub(r"\s+", " ", m.group(3)).strip()
            chapters.append({"n": n, "title": title, "beats": [body[:420]]})
        return [{"act": 1, "name": "Arco principal", "chapters": chapters}]

    # Fallback: bullets/linhas numeradas de uma secao de arco/rumo
    section = ""
    for title, body in split_sections(plot):
        low = title.lower()
        if any(k in low for k in ("arco", "ato ", "atos", "como a história", "como a historia", "eventos e gatilhos")):
            section += "\n" + body
    lines = []
    for raw in re.split(r"\n+", section):
        line = raw.strip()
        if not line:
            continue
        if line.startswith(("- ", "•")) or re.match(r"^\d+[\.\)]\s+", line):
            line = re.sub(r"^(\d+[\.\)]|[-•])\s*", "", line)
            lines.append(line[:220])
        elif len(line) > 30 and not line.startswith("#"):
            lines.append(line[:220])
    lines = lines[:5]
    if not lines:
        lines = [first_sentences(plot, 2, 300)] if plot else ["Abertura"]
    return [{"act": 1, "name": "Arco principal", "chapters": [
        {"n": 1, "title": "Abertura", "beats": lines[:5]}
    ]}]


def build_lore(story: dict) -> list[dict]:
    plot = story.get("promptPlot") or ""
    lore = []
    intro = clean_plain(story.get("intro") or "")
    if intro:
        lore.append({
            "keys": "contexto, mundo, abertura, cenário, cenario",
            "text": intro[:6000],
        })
    sections = []
    current = None
    buf = []
    for line in plot.splitlines():
        m = re.match(r"^\s*#{1,3}\s+(.+?)\s*$", line)
        if m:
            if current and "\n".join(buf).strip():
                sections.append((current, "\n".join(buf).strip()))
            current = m.group(1).strip()
            buf = []
        else:
            buf.append(line)
    if current and "\n".join(buf).strip():
        sections.append((current, "\n".join(buf).strip()))
    if not sections:
        sections = split_sections(plot)
    for title, body in sections:
        text = clean_prompt(f"{title}: {body}")
        if not text.strip():
            continue
        keys = re.sub(r"[^\w\sÀ-ÿ]", " ", title.lower())
        keys = re.sub(r"\s+", " ", keys).strip()
        lore.append({"keys": keys, "text": text[:8000]})
    return lore


def start_location_for(title: str) -> str:
    return {
        "Fios do destino": "O Bazar da Rua do Meio",
        "As Flores da Casa Íris": "Casa Íris — Rua das Três Lanternas",
        "Fios contratuais": "Solar de Jade Frio",
        "Fios da terra": "Mansão de Pedra Funda",
    }.get(title, title)


def economy_for(title: str) -> dict:
    if title == "Fios do destino":
        return {"caixa": 42, "divida": 90}
    if title == "Fios da terra":
        return {"caixa": 19, "divida": 300}
    return {}


def import_kagesekai_story(conn, sid: str, st: dict, chars: dict, now, fetch_art: bool):
    title = st.get("title") or "História"
    intro_plain = clean_plain(st.get("intro") or "")
    plot_summary = clean_plain(st.get("plotSummary") or "")
    world_name = f"Gwang — {title}"
    world_desc = (plot_summary + ("\n\n" + intro_plain[:900] if intro_plain else "")).strip()
    world_id = insert_world(conn, world_name, world_desc[:4000], now)

    cast_ids = []
    cast_map = {}
    for idx, cast_item in enumerate(st.get("cast") or []):
        cid = cast_item.get("characterId")
        full = chars.get(cid) or {}
        if not full:
            full = {
                "name": cast_item.get("name") or "NPC",
                "summary": cast_item.get("summary") or "",
                "description": cast_item.get("description") or "",
                "promptDescription": cast_item.get("description") or "",
            }
        avatar = download_art(full.get("cover") or "", f"ks_char_{cid}") if fetch_art else ""
        data = char_to_luminus(full, avatar)
        lum_id = insert_character(conn, world_id, data, now)
        key = f"C{idx + 1}"
        cast_ids.append(lum_id)
        cast_map[key] = lum_id

    first_msgs = st.get("firstMessages") or []
    opening = clean_plain(first_msgs[0]) if first_msgs else ""
    cover_url = st.get("cover") or ""
    cover = download_art(cover_url, f"ks_story_{sid}") if fetch_art else ""
    desc_text = plot_summary or intro_plain[:400]
    if plot_summary and intro_plain:
        desc_text = (plot_summary + "\n\n" + intro_plain[:700]).strip()
    story_row = {
        "title": title,
        "description": desc_text[:2000],
        "synopsis": plot_summary or intro_plain[:400],
        "rating": rating_for(st),
        "tags": list(st.get("tags") or []),
        "cover": cover,
        "opening": opening,
        "visibility": "private",
        "review_state": "draft",
    }
    start_loc = start_location_for(title)
    narrative = {
        "premise": (plot_summary or intro_plain[:1200])[:2000],
        "rules": build_rules(st),
        "arcs": build_arcs(st),
        "lore": build_lore(st),
        "start": {"location": start_loc, "scene": "Abertura"},
        "economy": economy_for(title),
        "scenes": [
            {
                "id": f"alt_{i}",
                "title": f"Abertura alternativa {i}",
                "text": clean_plain(m),
            }
            for i, m in enumerate(first_msgs[1:], start=2)
        ],
    }
    story_id = insert_story(conn, world_id, story_row, cast_ids, cast_map, narrative, now)
    lore_n = insert_lore(conn, world_id, narrative["lore"], now)
    insert_place(conn, world_id, {
        "name": start_loc,
        "kind": "ambiente",
        "description": (plot_summary or intro_plain[:600])[:1200],
        "atmosphere": "Ambiente inicial da história; use os detalhes do enredo e do guia narrativo.",
        "rules": "Cena de abertura; a história segue o promptPlot e o guia importados do KAGESEKAI.",
        "tags": ["inicio", "kagesekai", "gwang"],
    }, now)
    # Personagens sem capa e sem cast: criados manualmente para a Casa Íris.
    print(
        f"[import] {title!r} -> story #{story_id} (world #{world_id}) "
        f"cast={len(cast_ids)} lore={lore_n} cover={bool(cover)}"
    )
    return story_id


def import_casa_iris(conn, sid: str, st: dict, now, fetch_art: bool):
    """A Casa Íris veio sem cast no KAGESEKAI; criamos as fichas a partir do promptPlot."""
    title = st.get("title") or "As Flores da Casa Íris"
    intro_plain = clean_plain(st.get("intro") or "")
    plot = clean_prompt(st.get("promptPlot") or "")
    plot_summary = clean_plain(st.get("plotSummary") or "")
    world_name = f"Gwang — {title}"
    world_desc = (plot_summary + ("\n\n" + intro_plain[:900] if intro_plain else "")).strip()
    world_id = insert_world(conn, world_name, world_desc[:4000], now)
    base_secret = "A Casa Íris esconde o túnel da adega e a rede de fuga de demi-humanos sem registro; o inspetor Baek quer nomes, rotas e os sem registro. Madama Yeon morreu há duas semanas e deixou a casa para você."
    people = [
        {
            "name": "Hana", "age": 26, "race": "Leporina (povo-coelha)",
            "summary": "Coelha de 26 anos, gerente da Casa Íris: livro-caixa, chá quente e a paciência de quem já viu de tudo.",
            "appearance": "Mulher adulta leporina, orelhas longas e brancas que entregam cada emoção, postura prática de quem administra uma casa de licença.",
            "personality": "Paciente, prática, leal às meninas da casa; guarda as chaves e metade dos segredos da Casa Íris. Desconfia de quem herda uma casa de graça, mas mede por atos.",
            "backstory": "Foi a primeira menina que Madama Yeon recolheu; cresceu na Casa Íris e hoje é gerente e tesoureira de fato.",
            "speech_style": "Calma, direta, calorosa sem ser ingênua; oferece chá antes de cobrar explicação.",
            "secret": "Sabe do túnel da adega e da rede de fuga; protege as meninas antes de proteger a casa.",
        },
        {
            "name": "Sena", "age": 24, "race": "Felina (povo-gata)",
            "summary": "Gata de 24 anos, gazuas na bota e sorriso rápido: desconfia de todo humano por princípio e de quem herda uma casa de graça por esporte.",
            "appearance": "Mulher adulta felina, ágil, expressão afiada, roupas práticas com gazuas escondidas na bota.",
            "personality": "Desconfiada, rápida, sarcástica; testa quem chega e protege quem dorme na casa. Recebe pela porta dos fundos quem chega de noite sem documento.",
            "backstory": "Cresceu entre as ruas de Wolhwa e foi acolhida pela Casa Íris; conhece cada beco e cada porta dos fundos da Rua das Três Lanternas.",
            "speech_style": "Curta, mordaz, com humor seco; responde com outra pergunta quando não confia.",
            "secret": "Sabe quem entra e sai sem registro; mantém contato com a rede que manda gente pelo rio.",
        },
        {
            "name": "Riu", "age": 29, "race": "Raposa (kitsune de uma cauda)",
            "summary": "Raposa de 29 anos que canta no salão e escuta tudo: cobra em segredos o que não cobra em moedas e conhece os nomes das amantes dos deputados.",
            "appearance": "Mulher adulta raposa, elegante, olhos atentos; presença de palco e sorriso calculado.",
            "personality": "Encantadora, observadora, negociadora; escuta mais do que fala e sabe o preço de cada favor. Leal às meninas da casa, mas não entrega segredos de graça.",
            "backstory": "Cantora da Casa Íris; transformou o salão em rede de informações e usa a arte para ler os clientes.",
            "speech_style": "Aveludada, irônica, com pausas de quem mede a reação; canta melhor do que responde.",
            "secret": "Conhece segredos de deputados e clientes; pode ser aliada ou a razão pela qual uma informação vaza para o Escritório de Pureza.",
        },
        {
            "name": "Mira", "age": 30, "race": "Loba (povo-lobo)",
            "summary": "Loba de 30 anos, a porta, o corredor e o silêncio. Não fala com estranhos, e a porta não precisa.",
            "appearance": "Mulher adulta loba, alta e silenciosa, presença de guardiã; roupas escuras e práticas.",
            "personality": "Calada, feroz, protetora; fala pouco e observa tudo. Quem ameaça a casa encontra a mão dela antes de encontrar a porta.",
            "backstory": "Foi acolhida pela Casa Íris depois de perder a matilha; protege a porta e as meninas como quem protege família.",
            "speech_style": "Frases curtas, roucas, quase sussurradas; prefere um olhar a uma explicação.",
            "secret": "Sabe quem se aproxima da casa antes de qualquer um; desconfia de Baek e já pensou em resolver o problema com as próprias mãos.",
        },
        {
            "name": "Rumi", "age": 22, "race": "Cerva (povo-cerva)",
            "summary": "Cerva de 22 anos, fugida de um centro de serviço; dorme atrás da adega, no porão da Casa Íris, e é a primeira que ficou ali por tempo demais.",
            "appearance": "Mulher adulta cerva, pequena e assustada, orelhas atentas, roupas simples e sujas de estrada.",
            "personality": "Tímida, alerta, grata por qualquer gesto de cuidado; ainda não sabe em quem confiar. Fugiu de um centro de serviço e tem medo de ser devolvida.",
            "backstory": "Chegou há duas semanas pelo túnel da adega; a janela para atravessar o rio fechou e ninguém sabe quando reabre.",
            "speech_style": "Baixa, hesitante, frases curtas; evita olhar nos olhos até se sentir segura.",
            "secret": "Sabe o que viu no centro de serviço e pode reconhecer gente do Escritório de Pureza; é a primeira escolha grande da história.",
        },
        {
            "name": "Velho Wook", "age": 64, "race": "Humano",
            "summary": "Cozinheiro, zelador e o único homem em quem as meninas dormem confiadas na Casa Íris.",
            "appearance": "Homem idoso, mãos grossas de cozinheiro, avental gasto, olhar tranquilo.",
            "personality": "Leal, discreto, prático; cuida da cozinha e da manutenção e finge não ver o que não precisa ver.",
            "backstory": "Trabalha na Casa Íris desde antes de Madama Yeon adoecer; conhece cada tabuado e cada válvula da casa.",
            "speech_style": "Pausado, simples, com humor seco de quem já viu de tudo.",
            "secret": "Sabe do túnel e ajuda a manter a adega; não fala disso com estranhos.",
        },
        {
            "name": "Inspetor Baek", "age": 45, "race": "Humano",
            "summary": "Inspetor do Escritório de Pureza de Wolhwa: voz mansa, roupas impecáveis e cortesia de quem aperta a mão como quem cumprimenta um sócio.",
            "appearance": "Homem adulto de meia-idade, traje impecável, sorriso educado, olhos que não perdem detalhe.",
            "personality": "Cortês, paciente, implacável; não tem pressa e gosta de voltar outra vez. Quer nomes, rotas e demi-humanos sem registro.",
            "backstory": "Vai abrir a revisão da Casa Íris em três dias, com a Lei de Reassentamento e uma proposta: a casa continua aberta se o dono entregar nomes, rotas e os sem registro.",
            "speech_style": "Educado, pausado, escolhe as palavras com cuidado; nunca eleva a voz.",
            "secret": "Conhece o nome de Madama Yeon melhor do que devia; tem interesse próprio na rede de fuga e no que a casa esconde.",
        },
    ]
    cast_ids = []
    cast_map = {}
    for idx, person in enumerate(people):
        data = {
            "kind": "npc",
            "name": person["name"],
            "avatar": "",
            "tagline": person["summary"],
            "description_public": person["summary"],
            "persona": "",
            "greeting": person["summary"],
            "appearance": person["appearance"],
            "personality": person["personality"],
            "backstory": person["backstory"],
            "speech_style": person["speech_style"],
            "likes": "",
            "dislikes": "",
            "fears": "",
            "relationship": "",
            "secrets": f"{person['secret']}\n\n{base_secret}",
            "example_dialogue": "",
            "tags": f"{person['race'].lower()},adulto,m17,casa íris,gwang",
            "visual_prompt": "",
        }
        lum_id = insert_character(conn, world_id, data, now)
        key = f"C{idx + 1}"
        cast_ids.append(lum_id)
        cast_map[key] = lum_id

    first_msgs = st.get("firstMessages") or []
    opening = clean_plain(first_msgs[0]) if first_msgs else ""
    story_row = {
        "title": title,
        "description": (plot_summary + ("\n\n" + intro_plain[:700] if intro_plain else "")).strip()[:2000],
        "synopsis": plot_summary or intro_plain[:400],
        "rating": rating_for(st),
        "tags": ["dark fantasy", "demi-humano", "drama", "mistério", "político", "m17"],
        "cover": "",
        "opening": opening,
        "visibility": "private",
        "review_state": "draft",
    }
    start_loc = "Casa Íris — Rua das Três Lanternas"
    narrative = {
        "premise": (plot_summary or intro_plain[:1200])[:2000],
        "rules": [
            "Guia da história (KAGESEKAI promptPlot):\n" + plot,
            "A história começa na noite em que você atravessa a porta verde, três dias antes da revisão. O dia a dia da casa, a inspeção de Baek, Rumi, o túnel e o Dia da Fundação são os eixos.",
            "Cenas de intimidade são sugeridas e cortadas antes do detalhe (M17); violência curta, pesada e rara. Nenhuma personagem é presente de herança.",
        ],
        "arcs": build_arcs(st),
        "lore": build_lore(st),
        "start": {"location": start_loc, "scene": "Três dias antes da revisão"},
        "economy": {},
        "scenes": [
            {"id": f"alt_{i}", "title": f"Abertura alternativa {i}", "text": clean_plain(m)}
            for i, m in enumerate(first_msgs[1:], start=2)
        ],
    }
    story_id = insert_story(conn, world_id, story_row, cast_ids, cast_map, narrative, now)
    lore_n = insert_lore(conn, world_id, narrative["lore"], now)
    insert_place(conn, world_id, {
        "name": start_loc,
        "kind": "ambiente",
        "description": "Casa Íris, a mais antiga casa de licença de demi-humanos de Wolhwa: salão de veludo gasto, cortinas pesadas, piano, sete quartos, escritório com retrato coberto e uma adega que dá num túnel para o canal.",
        "atmosphere": "Lanternas brancas e uniformes cinza na rua; dentro, calor de cozinha, chá e tensão política.",
        "rules": "A casa vive de contratos, regras e escolhas; a inspeção de Baek chega em três dias e Rumi está escondida atrás da adega.",
        "tags": ["casa íris", "wolhwa", "início", "kagesekai"],
    }, now)
    print(
        f"[import] {title!r} -> story #{story_id} (world #{world_id}) "
        f"cast={len(cast_ids)} (fichas criadas do promptPlot) lore={lore_n}"
    )
    return story_id


def import_jardim(conn, now):
    seed = json.load(open(JARDIM_SEED, encoding="utf-8"))
    world_id = insert_world(
        conn, seed["world"]["name"], seed["world"]["description"], now
    )
    ids = {}
    for c in seed["characters"]:
        lum_id = insert_character(
            conn,
            world_id,
            {
                "kind": "npc",
                "name": c["name"],
                "avatar": c.get("avatar", ""),
                "tagline": c.get("tagline", ""),
                "description_public": c.get("tagline", ""),
                "persona": c.get("persona", ""),
                "greeting": c.get("greeting", ""),
                "appearance": c.get("appearance", ""),
                "personality": c.get("personality", ""),
                "backstory": c.get("backstory", ""),
                "speech_style": c.get("speech_style", ""),
                "likes": c.get("likes", ""),
                "dislikes": c.get("dislikes", ""),
                "fears": c.get("fears", ""),
                "relationship": c.get("relationship", ""),
                "secrets": c.get("secrets", ""),
                "example_dialogue": c.get("example_dialogue", ""),
                "tags": c.get("tags", ""),
                "visual_prompt": c.get("visual_prompt", ""),
            },
            now,
        )
        ids[c["key"]] = lum_id
    cast_keys = seed["story"].get("cast_keys", [])
    cast_ids = [ids[k] for k in cast_keys if k in ids]
    cast_map = {k: ids[k] for k in cast_keys if k in ids}
    story_row = dict(seed["story"])
    story_row.setdefault("visibility", "private")
    story_row["review_state"] = "draft"
    narrative = seed.get("narrative", {})
    story_id = insert_story(
        conn, world_id, story_row, cast_ids, cast_map, narrative, now
    )
    lore_n = insert_lore(conn, world_id, narrative.get("lore", []), now)
    for place in seed.get("places", []):
        insert_place(conn, world_id, place, now)
    print(
        f"[import] {seed['story']['title']!r} -> story #{story_id} (world #{world_id}) "
        f"cast={len(cast_ids)} lore={lore_n} places={len(seed.get('places', []))}"
    )
    return story_id


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(HERE, "data.db"))
    ap.add_argument("--no-art", action="store_true")
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--no-wipe", action="store_true")
    args = ap.parse_args()

    db.DB_PATH = args.db
    if not args.no_backup and os.path.exists(args.db):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = f"{args.db}.bak-kagesekai-{stamp}"
        shutil.copy2(args.db, backup)
        print(f"[backup] {backup}")
    db.init()
    conn = db.connect()
    try:
        if not args.no_wipe:
            wipe_narratives(conn)
        storylines = json.load(open(STORYLINES, encoding="utf-8"))
        chars = json.load(open(CHARACTERS, encoding="utf-8"))
        now = time.time()
        fetch_art = not args.no_art
        for sid in STORY_ORDER:
            st = storylines.get(sid)
            if not st or "title" not in st:
                print(f"[skip] {sid} ausente")
                continue
            if st["title"] == "As Flores do Jardim dos Prazeres":
                import_jardim(conn, now)
            elif st["title"] == "As Flores da Casa Íris":
                import_casa_iris(conn, sid, st, now, fetch_art)
            else:
                import_kagesekai_story(conn, sid, st, chars, now, fetch_art)
            conn.commit()
        print("\n=== resultado ===")
        for row in conn.execute("SELECT id, title, rating, cast_ids, cover FROM stories ORDER BY id"):
            print(row["id"], row["title"], row["rating"], row["cast_ids"], row["cover"])
        print(
            "personagens:", conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0],
            "| fatos:", conn.execute("SELECT COUNT(*) FROM world_facts").fetchone()[0],
            "| lugares:", conn.execute("SELECT COUNT(*) FROM places").fetchone()[0],
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
