"""guard.py — Fase 2: gate pos-geracao (anti-puppeting, anti-vazamento, repeticao).

Deterministico para detectar; usa o modelo utilitario (9B Q5 na 2060) apenas
quando ha violacao, para reescrever cirurgicamente sem perder fatos/estilo.
"""

import re

STOP = {
    "de", "da", "do", "das", "dos", "que", "e", "o", "a", "os", "as", "um", "uma",
    "para", "por", "com", "no", "na", "nos", "nas", "ao", "aos", "em", "se", "sua",
    "seu", "ele", "ela", "voce", "você", "nao", "não", "mais", "como", "mas",
    "foi", "ser", "ter", "tem", "ja", "já", "pelo", "pela", "dos", "das", "isso",
}


def _norm(s):
    return re.sub(r"[^a-z0-9áéíóúâêíóúôãõàç ]", " ", (s or "").lower())


def _words(s):
    return [w for w in _norm(s).split() if len(w) >= 4 and w not in STOP]


FAMILY = {"filha", "filho", "pai", "mae", "mãe", "familia", "família",
          "irmao", "irmão", "irmaos", "irmãos"}

# Palavras comuns que aparecem em qualquer resumo de segredo e nao devem
# servir, sozinhas, para acusar vazamento. O guard so marca segredo quando
# duas pistas realmente especificas aparecem na mesma resposta.
_GENERIC = {
    "acabar", "acalmar", "ainda", "algum", "alguma", "antes", "aparece",
    "aparição", "aprendeu", "aprendido", "aquilo", "assim", "através", "cada",
    "cedo", "chega", "coisa", "coisas", "começa", "comprar", "contra",
    "cuidado", "deixa", "deixar", "depois", "desde", "direção", "durante",
    "ela", "elas", "ele", "eles", "entra", "entrou", "entre", "ergue",
    "escolha", "escreve", "escrever", "escrito", "espera", "está", "estava",
    "falava", "falou", "fica", "ficar", "final", "fora", "frente", "fundo",
    "homem", "hora", "instante", "inteira", "inteiro", "jade", "jogador",
    "lembra", "lembrança", "levou", "livre", "maior", "manhã", "medo",
    "mesma", "mesmo", "mãos", "nada", "narrador", "nenhuma", "nenhum",
    "noite", "nome", "nunca", "números", "onde", "outro", "outra",
    "paciente", "paciência", "paga", "pagaria", "palco", "passagem",
    "passou", "pedido", "pedir", "pensou", "perto", "pode", "podem", "pouco",
    "prazo", "precisa", "preço", "quando", "quer", "real", "recebeu",
    "seja", "semana", "sempre", "sentido", "sobre", "teme", "tempo", "toda",
    "todo", "última", "último", "usar", "vai", "vende", "vendida", "vez",
    "volta", "voltar", "zetsu", "jardim", "flor", "flores", "casa", "casas",
    "luxo", "distrito", "lanternas", "dívida", "dinheiro", "moeda", "moedas",
    "dia", "dias", "história", "verdade", "segredo", "segredos", "pista",
    "pistas", "própria", "próprio", "primeiro", "primeira", "graça",
    "conta", "contas", "lado", "dentro", "sozinha", "sozinho", "tudo",
    "aquela", "aquele", "aquilo", "ainda", "onde", "assim", "também",
}


def _narration_only(text):
    """Remove falas (aspas e travessao) antes de checar puppeting/interioridade.

    Fala de NPC pode conter "voce decide", "voce sente", etc. sem ser o
    narrador controlando o jogador. So a narracao fora de dialogo conta.
    """
    t = re.sub(r'"[^"]*"', " ", text or "")
    t = re.sub(r"[“”][^“”]*[“”]", " ", t)
    out = []
    for line in t.splitlines():
        if line.lstrip().startswith(("—", "–")):
            continue
        # dialogo com travessao no meio da linha: mantem so o antes do travessao
        line = re.split(r"\s[—–]\s+", line, maxsplit=1)[0]
        out.append(line)
    return "\n".join(out)


_PLAYER_ACTION_RE = re.compile(
    r"\b(voce|você|ren)\s+(?:n[ãa]o\s+)?("
    r"pega|pegou|levanta|levantou|senta|sentou|caminha|caminhou|puxa|puxou|"
    r"empurra|empurrou|avan[çc]a|avan[çc]ou|recua|recuou|hesita|hesitou|"
    r"diz|disse|fala|falou|concorda|concordou|recusa|recusou|aceita|aceitou"
    r")\b",
    re.I,
)

_ACTION_ROOTS = {
    "pega": ("peg",), "pegou": ("peg",),
    "levanta": ("levant",), "levantou": ("levant",),
    "senta": ("sent",), "sentou": ("sent",),
    "caminha": ("caminh",), "caminhou": ("caminh",),
    "puxa": ("pux",), "puxou": ("pux",),
    "empurra": ("empurr",), "empurrou": ("empurr",),
    "avanca": ("avan",), "avançou": ("avan",),
    "recua": ("recu",), "recuou": ("recu",),
    "hesita": ("hesit",), "hesitou": ("hesit",),
    "diz": ("diz", "diss", "dig"), "disse": ("diss", "diz", "dig"),
    "fala": ("fal",), "falou": ("fal",),
    "concorda": ("concord",), "concordou": ("concord",),
    "recusa": ("recus",), "recusou": ("recus",),
    "aceita": ("aceit",), "aceitou": ("aceit",),
}


_PLAYER_MENTAL_RE = re.compile(
    r"\b(voce|você|ren)\s+(?:n[ãa]o\s+)?(?:"
    r"decide|decidiu|pensa|pensou|quer|quis|sabe\s+que|entende\s+que|conclui|"
    r"lembra\s+que|lembrou\s+que|"
    r"(?:se\s+)?sente\s+(?:(?:um|uma|o|a|seu|sua)\s+)?(?:que\b|vontade|medo|raiva|desejo|prazer|culpa|"
    r"vergonha|alivio|alívio|tristeza|solidao|solidão|amor|odio|ódio|ciume|"
    r"ciúme|inseguranca|insegurança|esperanca|esperança|desespero|pavor|"
    r"tensao|tensão|nojo|saudade|euforia|panico|pânico|culpado|culpada|"
    r"envergonhado|envergonhada|ansioso|ansiosa|nervoso|nervosa|feliz|triste|"
    r"sozinho|sozinha|rejeitado|rejeitada|perdido|perdida|amado|amada)|"
    r"(?:se\s+)?sentiu\s+(?:(?:um|uma|o|a|seu|sua)\s+)?(?:que\b|vontade|medo|raiva|desejo|prazer|culpa|"
    r"vergonha|alivio|alívio|tristeza|solidao|solidão|amor|odio|ódio|ciume|"
    r"ciúme|inseguranca|insegurança|esperanca|esperança|desespero|pavor|"
    r"tensao|tensão|nojo|saudade|euforia|panico|pânico|culpado|culpada|"
    r"envergonhado|envergonhada|ansioso|ansiosa|nervoso|nervosa|feliz|triste|"
    r"sozinho|sozinha|rejeitado|rejeitada|perdido|perdida|amado|amada)"
    r")\b",
    re.I,
)


def _npc_interior_re(npc):
    """Regex para interioridade do NPC: "pensa Lala" / "Lala sente que...".

    A camera do Luminus narra o que o jogador percebe; pensamentos e sensacoes
    internas do NPC so podem aparecer como sinais externos.
    """
    name = str((npc or {}).get("name") or "").strip().split()
    if not name:
        return None
    first = re.escape(name[0])
    verbs = (
        r"(pensa|pensou|sente|sentiu|quer|quis|decide|decidiu|percebe|"
        r"percebeu|sabe|sabia|teme|temeu)"
    )
    return re.compile(rf"\b{verbs}\s+{first}\b|\b{first}\s+{verbs}\b", re.I)


def _public_words(npc):
    """Palavras que ja sao publicas na ficha e nao podem acusar vazamento."""
    if not npc:
        return set()
    fields = (
        "name", "tagline", "description_public", "appearance", "personality",
        "backstory", "speech_style", "relationship", "likes", "dislikes",
        "fears", "example_dialogue", "greeting",
    )
    words = set()
    for field in fields:
        words |= set(_words(npc.get(field) or ""))
    return words


def secret_terms(npc):
    secrets = (npc.get("secrets") or "") if npc else ""
    words = set(_words(secrets))
    if words & FAMILY:
        words |= FAMILY
    public = _public_words(npc)
    return {
        w for w in words
        if w not in public and w not in _GENERIC and len(w) >= 5
    }


def detect(narrative, npc, state, user_msg):
    issues = []
    nar_full = _norm(narrative)
    narration = _narration_only(narrative)
    nar = _norm(narration)
    umsg = _norm(user_msg)

    # 1) eco da acao/fala do jogador no inicio (so fora de dialogo)
    quoted = re.findall(r'"([^"]{12,})"', user_msg or "")
    for q in quoted:
        if _norm(q)[:40] in nar[:140]:
            issues.append("narra a fala do jogador")
            break
    if len(umsg) > 15:
        head = " ".join(umsg.split()[:9])
        if head and head in nar[:120]:
            issues.append("repete a acao do jogador")

    # 2) narra decisao/pensamento do jogador; so a narracao fora de dialogo.
    # Fala de NPC ("voce decide", "voce sente") nao e controle do jogador.
    if _PLAYER_MENTAL_RE.search(nar):
        issues.append("narra pensamento/decisao do jogador")

    # 2b) narra acao do jogador sem ele ter declarado. Estado ("voce esta"),
    # percepcao ("voce ve/ouve/sente") e falas de NPC sao permitidos.
    for match in _PLAYER_ACTION_RE.finditer(nar):
        verb = match.group(2).lower()
        roots = _ACTION_ROOTS.get(verb, (verb[:4],))
        if any(root in umsg for root in roots):
            continue  # o jogador ja declarou essa acao
        issues.append("narra acao do jogador")
        break

    # 3) O vazamento de segredo central NAO e detectado por palavras soltas:
    # fichas longas contem nomes/lugares comuns (Jardim, Zetsu, noite...) e
    # isso acusava cenas normais. O controle fica com o prompt, o NR das
    # fichas e o scrub explicito quando o motor pede.

    # 4) interioridade do NPC (quebra a camera: so sinais externos)
    npc_re = _npc_interior_re(npc)
    if npc_re and npc_re.search(narration or ""):
        issues.append("narra interioridade do NPC")

    # 5) repeticao de frases
    sents = [s.strip() for s in re.split(r"[.!?]", narrative or "") if len(s.strip()) > 50]
    if len(sents) != len(set(sents)):
        issues.append("repete frases")

    # 6) interioridade do NPC em italico (pensamento disfarcado de enfase)
    for italic in re.findall(r"\*([^*]{8,})\*", narration or ""):
        if re.search(
            r"\b(pensa|pensou|sente|sentiu|quer|queria|sabe|sabia|teme|temia|"
            r"lembra|lembrou|precisa|precisava|decide|decidiu)\b",
            italic,
            re.I,
        ):
            issues.append("narra interioridade do NPC")
            break

    # dedup
    out = []
    for i in issues:
        if i not in out:
            out.append(i)
    return out


_REWRITE_ISSUES = {
    "narra pensamento/decisao do jogador",
    "narra acao do jogador",
    "narra interioridade do NPC",
}


def needs_rewrite(issues):
    return any(issue in _REWRITE_ISSUES for issue in (issues or []))


def rewrite_prompt(narrative, issues, npc, user_msg):
    secrets = (npc.get("secrets") or "").strip() if npc else ""
    return (
        "Voce e um revisor de narrativa de RPG. Reescreva o texto abaixo corrigindo APENAS:\n"
        + "\n".join(f"- {i}" for i in issues)
        + "\n\nRegras obrigatorias:\n"
        "- Mantenha os mesmos fatos, personagens, tom e comprimento aproximado.\n"
        "- Corrija SO a narracao fora de dialogo. NUNCA remova nem reescreva falas "
        "entre aspas ou iniciadas por travessao: se um NPC diz 'voce decide' ou "
        "'voce sente', isso e fala dele, nao puppeting.\n"
        "- Na narracao, REMOVA frases que digam o que o jogador pensa, decide, "
        "deseja ou faz por conta propria (ex.: 'voce sente que', 'voce decide', "
        "'voce recua', 'voce pega'). O jogador e controlado pelo usuario; narre "
        "apenas o que ele percebe. NAO remova estado/percepcao permitidos "
        "('voce esta diante da porta', 'voce ve/ouve/sente o cheiro').\n"
        "- Nao faca o NPC despejar segredos centrais nem explique tudo de uma vez; "
        "informacoes publicas e cotidianas podem ficar.\n"
        "- Mantenha 2a pessoa para narrar o que o jogador PERCEBE, falas entre aspas e acoes em *italico*.\n"
        "- Responda apenas com a narrativa reescrita.\n\n"
        f"ACAO DO JOGADOR (nao repita):\n{user_msg}\n\n"
        f"TEXTO A REESCREVER:\n{narrative}"
    )


SAFE_SECRET_LINE = "A frase morre no ar antes de virar confissao."


def _safe_secret_line(npc=None):
    name = str((npc or {}).get("name") or "").strip()
    if not name:
        return SAFE_SECRET_LINE
    return f"{name.split()[0]} abre a boca, mas a frase morre no ar."


def _sentences(text):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+", text or "") if x.strip()]


def redact(narrative, issues, npc):
    if not issues:
        return narrative
    secrets = secret_terms(npc)
    out = []
    seen = set()
    echo_done = False
    for s in _sentences(narrative):
        low = _norm(s)
        toks = set(low.split())
        if (
            "narra pensamento/decisao do jogador" in issues
            and _PLAYER_MENTAL_RE.search(_norm(s))
        ):
            continue
        if "narra interioridade do NPC" in issues:
            npc_re = _npc_interior_re(npc)
            if npc_re and npc_re.search(s):
                continue
        if ("repete a acao do jogador" in issues or "narra a fala do jogador" in issues) and not out:
            continue
        if "vaza segredo nao solicitado" in issues and secrets:
            if any(w in toks for w in secrets):
                line = _safe_secret_line(npc)
                if not out or out[-1] != line:
                    out.append(line)
                continue
        if "repete frases" in issues:
            key = low.strip()
            if key in seen:
                continue
            seen.add(key)
        out.append(s.strip())
    return " ".join(out).strip()


def scrub(text, npc, allow_secrets=False):
    """Remove apenas as frases que tocam no segredo, preservando o paragrafo."""
    if allow_secrets:
        return text
    terms = secret_terms(npc)
    if not terms or not text:
        return text
    line = _safe_secret_line(npc)
    out = []
    for para in text.split("\n"):
        sentences = _sentences(para)
        if not sentences:
            out.append(para)
            continue
        kept = []
        replaced = False
        for sentence in sentences:
            toks = set(_norm(sentence).split())
            if toks & terms:
                replaced = True
                continue
            kept.append(sentence)
        if kept:
            out.append(" ".join(kept))
        elif replaced:
            if not out or out[-1].strip() != line:
                out.append(line)
    return "\n".join(out).strip()


def clean(text, issues, npc):
    t = text
    if "vaza segredo nao solicitado" in issues:
        t = scrub(t, npc)
    other = [i for i in issues if i != "vaza segredo nao solicitado"]
    if other:
        t = redact(t, other, npc)
    return t.strip()
