"""Limpeza de texto de ficha contra vazamento de instrucoes de prompt."""

from __future__ import annotations

import re

_META_HEADING = re.compile(
    r"^\s*(?:#+\s*)?(?:"
    r"diretrizes(?:\s+de\s+[^:\n]+)?|"
    r"estilo\s+de\s+fala(?:\s+e\s+di[aá]logos)?(?:\s+de\s+[^:\n]+)?|"
    r"regras(?:\s+de\s+[^:\n]+)?|"
    r"instru[cç][oõ]es(?:\s+[^:\n]+)?|"
    r"tom\s+geral(?:\s+da\s+narra[cç][aã]o)?|"
    r"\d+\.\s+[^\n:]{0,90}:"
    r")\s*$",
    re.I | re.M,
)

_NARRATOR_OPENER = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:"
    r"voc[eê]\s+narrar[aá]|"
    r"voc[eê]\s+[eé]\s+o\s+narrador|"
    r"narr[ea]|fale|demonstre|evite|use|mantenha|responda|escreva|crie|"
    r"priorize|misture|mostre|descreva|projete|"
    r"nunca\s+(?:narre|fale|use|revele|descreva|mostre|escreva|misture|"
    r"priorize|projete)|"
    r"sempre\s+(?:narre|fale|use|revele|descreva|mostre|escreva|misture|"
    r"priorize|projete)"
    r")\b",
    re.I,
)

_NARRATOR_SENTENCE = re.compile(
    r"\b(?:voc[eê]\s+narrar[aá]|"
    r"diretrizes\s+de\s+(?:comportamento|narra[cç][aã]o)|"
    r"estilo\s+de\s+fala|"
    r"tom\s+geral\s+da\s+narra[cç][aã]o|"
    r"narrar\s+(?:momentos|a\s+cena)|"
    r"narre\s+|fale\s+de\s+forma|demonstre\s+|"
    r"evite\s+(?:declara[cç][oõ]es|contato|usar)|"
    r"use\s+(?:pontua[cç][aã]o|um\s+tom|frases)|"
    r"mantenha\s+o\s+tom|"
    r"projete\s+a\s+a[cç][aã]o)\b",
    re.I,
)

_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")
_SPACE = re.compile(r"\s+")
_META_PERSON_PREP = re.compile(
    r"\b(no|na|do|da|ao|à|o|a|para\s+o|para\s+a|com\s+o|com\s+a|"
    r"entre\s+o|entre\s+a|pelo|pela)\s+"
    r"(?:jogador(?:/interlocutor)?|interlocutor)\b",
    re.I,
)
_META_PERSON = re.compile(r"\bjogador(?:/interlocutor)?\b|\binterlocutor\b", re.I)
_PREP_FEM = {
    "no": "na", "na": "na", "do": "da", "da": "da", "ao": "à", "à": "à",
    "o": "a", "a": "a",
    "para o": "para a", "para a": "para a", "com o": "com a",
    "com a": "com a", "entre o": "entre a", "entre a": "entre a",
    "pelo": "pela", "pela": "pela",
}

_FIELD_LIMITS = {
    "tagline": 180,
    "description_public": 700,
    "appearance": 700,
    "personality": 1400,
    "backstory": 1000,
    "speech_style": 1000,
    "likes": 300,
    "dislikes": 300,
    "fears": 300,
    "greeting": 1200,
    "example_dialogue": 1200,
}


def has_prompt_leak(value) -> bool:
    text = str(value or "")
    return bool(
        _NARRATOR_SENTENCE.search(text)
        or re.search(
            r"\b(?:diretrizes\s+de\s+comportamento|"
            r"estilo\s+de\s+fala\s+e\s+di[aá]logos|"
            r"voc[eê]\s+narrar[aá])\b",
            text,
            re.I,
        )
    )


def clean_character_text(value, limit: int | None = 1400) -> str:
    """Remove meta-instrucoes de narrador mantendo a descricao util da ficha."""
    text = str(value or "").replace("\r", "")
    if not text.strip():
        return ""
    text = _META_HEADING.sub("\n", text)
    blocks: list[str] = []
    for raw in re.split(r"\n\s*\n|\n", text):
        raw = _SPACE.sub(" ", raw).strip()
        if not raw:
            continue
        sentences: list[str] = []
        for sentence in _SENT_SPLIT.split(raw):
            sentence = sentence.strip(" -–—•\t")
            if not sentence:
                continue
            if _NARRATOR_OPENER.match(sentence):
                continue
            if _NARRATOR_SENTENCE.search(sentence):
                continue
            sentences.append(sentence)
        if sentences:
            blocks.append(" ".join(sentences))
    out = _SPACE.sub(" ", " ".join(blocks)).strip(" -;,:")
    out = _META_PERSON_PREP.sub(
        lambda m: f"{_PREP_FEM.get(m.group(1).lower(), 'com a')} outra pessoa",
        out,
    )
    out = _META_PERSON.sub("outra pessoa", out)
    if limit is not None and limit > 0:
        out = out[:limit].rstrip()
    return out


def clean_character_draft(draft: dict) -> dict:
    if not isinstance(draft, dict):
        return draft
    out = dict(draft)
    for key, limit in _FIELD_LIMITS.items():
        if key in out and isinstance(out.get(key), str):
            out[key] = clean_character_text(out[key], limit)
    return out


def clean_identity_anchors(anchors, limit: int = 420) -> list[str]:
    if not isinstance(anchors, list):
        return []
    out: list[str] = []
    for anchor in anchors:
        text = clean_character_text(anchor, limit)
        if text and text not in out:
            out.append(text)
    return out
