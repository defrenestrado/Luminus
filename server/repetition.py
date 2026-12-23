"""Guarda anti-repeticao: extrai frases repetidas das ultimas respostas."""

from __future__ import annotations

import re

_WORD = re.compile(r"[a-záéíóúâêôãõàç0-9]+", re.I)


def _words(text):
    return _WORD.findall((text or "").lower())


def used_phrases(texts, n=4, limit=8):
    """Devolve n-gramas que se repetem entre as ultimas respostas."""
    texts = [t for t in (texts or []) if t]
    freq = {}
    for text in texts[-3:]:
        words = _words(text)
        seen = set()
        for i in range(len(words) - n + 1):
            gram = " ".join(words[i : i + n])
            if gram in seen:
                continue
            seen.add(gram)
            freq[gram] = freq.get(gram, 0) + 1
    # tique repetido dentro da propria ultima resposta (trigramas)
    if texts:
        last = _words(texts[-1])
        count = {}
        for i in range(len(last) - 2):
            gram = " ".join(last[i : i + 3])
            count[gram] = count.get(gram, 0) + 1
        for gram, times in count.items():
            if times >= 2:
                freq[gram] = freq.get(gram, 0) + times
    ranked = sorted(freq.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    out = []
    for gram, times in ranked:
        if times < 2:
            continue
        if any(gram in other for other in out):
            continue
        out.append(gram)
        if len(out) >= limit:
            break
    return out


def block(texts, limit=8):
    phrases = used_phrases(texts, limit=limit)
    if not phrases:
        return ""
    lines = [
        "## NAO REPITA (ja usado nas ultimas respostas; mude o angulo ou a consequencia)"
    ]
    lines.extend(f'- "{p}"' for p in phrases)
    return "\n".join(lines)
