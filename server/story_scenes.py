"""story_scenes.py — diretor de cenas especiais (camada "Kage Sekai pessoal").

Motor determinístico de cenas de vínculo: escolhe a cena da vez, calcula a
variante pela confiança + tratamento e aplica as consequências no ledger.

Regras (do SISTEMA_DE_CENAS):
  - confiança (0-10) é o que o personagem acredita; tratamento (-3..+3) é o que
    o jogador faz. São eixos separados: confiança alta com tratamento negativo
    é história de abuso, não romance.
  - nivel = clamp(base(conf) + mod(trato), -1, 2)
      -1 recaída | 0 fria | 1 tensa | 2 aberta
  - uma cena especial por capítulo; nenhuma se repete.
  - quebrar uma trava fecha a rota para sempre.

Nada aqui chama LLM. O texto da variante vai ao Narrador como bloco autorizado.
"""

from __future__ import annotations

CENA_POR_CAPITULO = 1


# ---------------------------------------------------------------- cenas

def _s(**kw):
    kw.setdefault("delta", {0: 0, 1: 1, 2: 1})
    kw.setdefault("flags", {})
    kw.setdefault("cost", {})
    kw.setdefault("cond", "sempre")
    kw.setdefault("tipo", "cuidado")
    return kw


SCENES = [
    # ------------------------------------------------------------ LUMI
    _s(
        id="L1", npc="L", titulo="A lamparina", tipo="cuidado",
        caps=(3, 4), peso=3, cond="primeira_noite",
        variants={
            0: "Ela dorme no corredor, de costas para a parede, longe da luz. Diz que "
               "não precisa. As antenas seguem a lamparina mesmo assim, o tempo todo.",
            1: "Ela pede baixinho para deixar acesa e se desculpa três vezes na mesma "
               "frase. Não explica por quê.",
            2: "Ela pede a lamparina e explica: escuro sem Qi é afogamento. É a primeira "
               "vez que ela nomeia o próprio medo.",
        },
        flags={0: ["luz_negada"], 1: ["luz_pedida"], 2: ["luz_pedida", "medo_nomeado"]},
        cost={0: {"apagamento": 2}},
    ),
    _s(
        id="L2", npc="L", titulo="O primeiro fio", tipo="oficio",
        caps=(4, 5), peso=2,
        variants={
            0: "Ela tece escondida de madrugada. De manhã há um rolo na prateleira e "
               "nenhuma palavra sobre ele.",
            1: "Ela tece na sua frente e para na hora em que você olha, com as mãos no colo.",
            2: "Ela põe o fio na sua mão e ensina a segurar sem arrebentar. O fio é quente.",
        },
        flags={1: ["fio_visto"], 2: ["fio_ensinado"]},
    ),
    _s(
        id="L3", npc="L", titulo="A fome", tipo="crise",
        caps=(5, 6), peso=4, cond="apagamento>=4",
        variants={
            0: "Ela nega até desmaiar. Você a encontra no chão do depósito, ainda "
               "segurando a tesoura.",
            1: "Ela puxa Qi de você dormindo. Acorda com a mão na sua e chora de vergonha.",
            2: "Ela pede antes: mão estendida, olho no olho, sem desculpa. \"Posso?\"",
        },
        delta={0: 0, 1: 1, 2: 1},
        flags={0: ["fome_negada"], 1: ["fome_dormindo"], 2: ["fome_pedida"]},
        cost={0: {"apagamento": 2}, 1: {"apagamento": -2}, 2: {"apagamento": -2}},
    ),
    _s(
        id="L4", npc="L", titulo="A isca", tipo="passado",
        caps=(5, 6, 7), peso=2,
        variants={
            0: "\"Fui pega. Só isso.\" Ela muda de assunto e vai arrumar prateleira.",
            1: "Ela conta a fogueira na orla e para no meio, quando chega na parte das "
               "que voaram primeiro.",
            2: "Ela diz o nome da vila — e o nome das que não voltaram. Nunca tinha dito "
               "em voz alta.",
        },
        flags={2: ["vila_nomeada"]},
    ),
    _s(
        id="L5", npc="L", titulo="O espelho", tipo="autoimagem",
        caps=(6, 7, 8), peso=2,
        variants={
            0: "Ela cobre o rosto com o manto quando percebe que você está olhando.",
            1: "Ela deixa você ver uma cicatriz. Só uma. Depois vira o rosto.",
            2: "Ela pede que você diga o que vê — e acredita na resposta.",
        },
        flags={2: ["rosto_visto"]},
    ),
    _s(
        id="L6", npc="L", titulo="A dívida de Qi", tipo="cuidado",
        caps=(6, 7, 8), peso=3,
        variants={
            0: "Ela descobre quanto custa alimentá-la e não se importa: \"Você me comprou. "
               "É seu problema.\"",
            1: "Ela descobre, se culpa e tenta tecer menos para não dar trabalho.",
            2: "Ela propõe um limite juntos: quanto por dia, até onde. Negocia como igual.",
        },
        flags={2: ["limite_combinado"]},
    ),
    _s(
        id="L7", npc="L", titulo="A chuva", tipo="crise",
        caps=(7, 8, 9), peso=3, cond="chuva",
        variants={
            0: "Pânico silencioso no canto, asas fechadas, sem pedir nada.",
            1: "Ela te chama pelo nome — e é a primeira vez que usa seu nome.",
            2: "Ela segura sua mão até passar e não solta quando passa.",
        },
        flags={1: ["nome_dito"], 2: ["nome_dito", "mao_segurada"]},
        cost={0: {"apagamento": 1}, 2: {"apagamento": -1}},
    ),
    _s(
        id="L8", npc="L", titulo="A escolha", tipo="virada",
        caps=(9,), peso=5, cond="oferta_qi",
        variants={
            0: "Ela aceita o cristal e vai. Você a vê atravessar a porta sem olhar para trás.",
            1: "Ela hesita, olha para você, não decide — e a decisão fica pendurada.",
            2: "Ela recusa o cristal e diz por quê. A razão não é você: é ela.",
        },
        delta={0: -2, 1: 0, 2: 2},
        flags={0: ["lumi_partiu"], 2: ["lumi_escolheu"]},
        lock_route="L",
    ),
    _s(
        id="L9", npc="L", titulo="O primeiro toque sem fome", tipo="romance",
        caps=(10, 11, 12), peso=5, cond="conf>=7_sem_transacao",
        variants={
            0: "Ela recua e pede desculpa. A cena não acontece.",
            1: "Ela recua e pede desculpa. A cena não acontece.",
            2: "É ela que pede. Não para se alimentar. É a primeira vez que ela não tem "
               "uma desculpa técnica para ficar perto.",
        },
        delta={2: 2},
        flags={2: ["toque_sem_fome"]},
        lock_route="L",
    ),

    # ------------------------------------------------------------ CINNAMON
    _s(
        id="C1", npc="C", titulo="A oferta", tipo="teste",
        caps=(3, 4), peso=4,
        variants={
            0: "Ela se oferece com o script do Jardim, palavra por palavra, como quem "
               "recita preço.",
            1: "Ela se oferece e ri sem olhar nos olhos. Sabe que está sendo vista.",
            2: "Ela se oferece; quando você recusa, diz \"não precisa\" — e fica "
               "desconcertada por ter dito.",
        },
        flags={},
        choices={
            "aceitar": {"flags": ["transacao"], "delta": -1},
            "recusar": {"flags": ["oferta_recusada"], "delta": 1},
            "humilhar": {"flags": ["oferta_humilhada"], "delta": -2, "trato": -1},
        },
    ),
    _s(
        id="C2", npc="C", titulo="O nome", tipo="identidade",
        caps=(4, 5, 6), peso=3,
        variants={
            0: "Ela aceita \"Cinnamon\" sem reagir. É o nome que o Jardim deu.",
            1: "Ela pergunta se pode escolher outro — e se arrepende de perguntar.",
            2: "Ela escolhe um nome e conta por quê. Daqui em diante, errar o nome custa.",
        },
        flags={2: ["nome_escolhido"]},
    ),
    _s(
        id="C3", npc="C", titulo="O balcão", tipo="trabalho",
        caps=(4,), peso=3,
        variants={
            0: "Ela atua o estereótipo até o nobre ir embora. Depois lava as mãos por "
               "dois minutos.",
            1: "Ela atende seco, sem doçura, e o nobre reclama com você.",
            2: "Ela atende como gente — e se segura para não rir quando o nobre não sabe "
               "o que fazer com isso.",
        },
        flags={2: ["atendeu_como_gente"]},
        cost={2: {"suspeita": 1}},
    ),
    _s(
        id="C4", npc="C", titulo="A fita", tipo="corpo",
        caps=(5, 6, 7), peso=2,
        variants={
            0: "Ela cobre os braços e muda de assunto com uma piada.",
            1: "Ela deixa você ver uma cicatriz. Depois puxa a manga.",
            2: "Ela tira todas as fitas e conta de onde veio uma delas.",
        },
        flags={2: ["fitas"]},
    ),
    _s(
        id="C5", npc="C", titulo="O Jardim", tipo="passado",
        caps=(6, 7, 8), peso=3,
        variants={
            0: "Ela conta como piada, no meio de outra história, e espera que você ria.",
            1: "Ela conta sério e para no meio: \"Depois eu termino.\"",
            2: "Ela diz o que o corpo dela não faz mais — e o que decidiu fazer com isso.",
        },
        flags={2: ["jardim_contado"]},
    ),
    _s(
        id="C6", npc="C", titulo="O mapa", tipo="segredo",
        caps=(7, 8), peso=4,
        variants={
            0: "Ela esconde o mapa. Você o encontra depois, dobrado dentro de um pote de ervas.",
            1: "Ela mostra o mapa para te testar e observa sua cara enquanto você lê.",
            2: "Ela entrega o mapa na sua mão, sem condição.",
        },
        flags={1: ["mapa_visto"], 2: ["mapa_entregue"]},
    ),
    _s(
        id="C7", npc="C", titulo="O ciúme", tipo="conflito",
        caps=(5, 6, 7, 8), peso=3, cond="alimentou_recente",
        variants={
            0: "Ela sorri, elogia, e no dia seguinte o estoque da Lumi aparece "
               "\"reorganizado\".",
            1: "Ela cobra na frente da outra: \"Ela ganha Qi e eu ganho o quê?\"",
            2: "Ela pergunta por que dói — e não aceita resposta fácil.",
        },
        flags={0: ["ciume_atuado"], 2: ["ciume_dito"]},
        cost={0: {"conf_L": -1}},
    ),
    _s(
        id="C8", npc="C", titulo="A bomba", tipo="virada",
        caps=(9, 10), peso=5,
        variants={
            0: "Ela mente sobre o armazém. A mentira é boa; você só descobre depois.",
            1: "Ela admite pela metade e espera sua reação antes de terminar a frase.",
            2: "Ela pede um terceiro caminho. Não pede permissão: pede ajuda.",
        },
        flags={1: ["armazem_meio"], 2: ["armazem_terceiro_caminho"]},
        lock_route="C",
    ),
    _s(
        id="C9", npc="C", titulo="O que não foi pago", tipo="romance",
        caps=(10, 11, 12), peso=5, cond="conf>=7_sem_transacao",
        variants={
            0: "Ela cobra — com dinheiro, com favor, com o que for. A cena não acontece.",
            1: "Ela cobra — com dinheiro, com favor, com o que for. A cena não acontece.",
            2: "Ela faz algo por você que não foi paga, e deixa você ver que fez. É o "
               "primeiro presente da vida dela.",
        },
        delta={2: 2},
        flags={2: ["nao_pago"]},
        lock_route="C",
    ),

    # ------------------------------------------------------------ AS DUAS
    _s(
        id="S1", npc="S", titulo="O jantar", tipo="convivencia",
        caps=(6, 7, 8), peso=2,
        variants={
            0: "Comem em turnos. Ninguém senta. A mesa fica posta e ninguém usa.",
            1: "Sentam, em silêncio, e a Cinnamon fala por todos.",
            2: "A Lumi fala da vila e a Cinnamon ri de verdade — e se assusta com o "
               "próprio riso.",
        },
        ambos=True,
        flags={2: ["jantar"]},
    ),
    _s(
        id="S2", npc="S", titulo="A briga", tipo="lealdade",
        caps=(8, 9, 10), peso=4, cond="trato>=0",
        variants={
            0: "A Cinnamon usa Qi da Lumi na sua frente. A Lumi não diz nada. Você vê.",
            1: "Elas discutem e te chamam para escolher um lado.",
            2: "Elas resolvem sem você — e depois te contam o que decidiram. Você não foi "
               "consultado, e isso é a vitória.",
        },
        ambos=True,
        flags={2: ["briga_resolvida"]},
        cost={0: {"conf_L": -1}},
    ),
]

SCENE_BY_ID = {s["id"]: s for s in SCENES}


# ---------------------------------------------------------------- estado

def default_story():
    return {
        "cap": 1,
        "conf": {},          # {"L": 0, "C": 0} ou por character_id
        "trato": 0,
        "suspeita": 0,
        "dissonancia": 0,
        "apagamento": {},    # {"L": 0}
        "used": [],
        "flags": {},
        "route": "aberta",
        "bind": {},          # {"L": char_id, "C": char_id}
        "active": None,
        "history": [],
    }


def ensure_story(state):
    """Normaliza e devolve state['story'] (cria se faltar)."""
    raw = state.get("story")
    story = default_story()
    if isinstance(raw, dict):
        for key, value in raw.items():
            if key in story and isinstance(story[key], dict) and isinstance(value, dict):
                story[key].update(value)
            else:
                story[key] = value
    if not isinstance(story.get("conf"), dict):
        story["conf"] = {}
    if not isinstance(story.get("apagamento"), dict):
        story["apagamento"] = {}
    if not isinstance(story.get("used"), list):
        story["used"] = []
    if not isinstance(story.get("history"), list):
        story["history"] = []
    try:
        story["trato"] = max(-3, min(3, int(story.get("trato") or 0)))
    except (TypeError, ValueError):
        story["trato"] = 0
    try:
        story["cap"] = max(1, int(story.get("cap") or 1))
    except (TypeError, ValueError):
        story["cap"] = 1
    for key in ("suspeita", "dissonancia"):
        try:
            story[key] = max(0, int(story.get(key) or 0))
        except (TypeError, ValueError):
            story[key] = 0
    state["story"] = story
    return story


def _key(story, npc):
    """Resolve 'L'/'C' para o character_id do elenco, se houver vínculo."""
    bind = story.get("bind") if isinstance(story.get("bind"), dict) else {}
    value = bind.get(npc, npc)
    # ledger passa por JSON: chaves viram string, então normalizamos aqui
    return str(value)


def conf_of(story, npc):
    key = _key(story, npc)
    try:
        return max(0, min(10, int((story.get("conf") or {}).get(key) or 0)))
    except (TypeError, ValueError):
        return 0


def set_conf(story, npc, value):
    key = _key(story, npc)
    story.setdefault("conf", {})[key] = max(0, min(10, int(value)))


def apagamento_of(story, npc="L"):
    key = _key(story, npc)
    try:
        return max(0, min(10, int((story.get("apagamento") or {}).get(key) or 0)))
    except (TypeError, ValueError):
        return 0


def add_apagamento(story, npc, delta):
    key = _key(story, npc)
    story.setdefault("apagamento", {})[key] = max(0, min(10, apagamento_of(story, npc) + int(delta)))


# ---------------------------------------------------------------- fórmula

def level_for(conf, trato):
    """clamp(base(conf) + mod(trato), -1, 2)."""
    conf = max(0, min(10, int(conf)))
    trato = max(-3, min(3, int(trato)))
    base = 0 if conf < 4 else 1 if conf <= 6 else 2
    mod = -1 if trato <= -1 else 0 if trato <= 1 else 1
    return max(-1, min(2, base + mod))


LEVEL_NAME = {-1: "Recaída", 0: "Fria", 1: "Tensa", 2: "Aberta"}


def _cond_ok(name, story, ctx):
    ctx = ctx or {}
    if name in (None, "", "sempre"):
        return True
    if name == "primeira_noite":
        return bool(ctx.get("first_night")) or story.get("cap", 1) <= 3
    if name == "apagamento>=4":
        return apagamento_of(story, "L") >= 4
    if name == "conf>=7_sem_transacao":
        npc = ctx.get("npc")
        if npc not in ("L", "C"):
            return False
        flags = story.get("flags") or {}
        if "transacao" in flags:
            return False
        return conf_of(story, npc) >= 7
    if name == "chuva":
        return bool(ctx.get("weather") == "chuva")
    if name == "oferta_qi":
        return bool(ctx.get("oferta_qi"))
    if name == "alimentou_recente":
        return int(ctx.get("fed_turns_ago", 99)) <= 2
    if name == "trato>=0":
        return int(story.get("trato", 0)) >= 0
    return False


def eligible(story, scene, cap, ctx=None):
    if scene["id"] in (story.get("used") or []):
        return False
    if cap not in scene.get("caps", ()):
        return False
    if scene.get("tipo") == "romance":
        npc = scene.get("npc")
        route = story.get("route") or "aberta"
        if route not in ("aberta", npc):
            return False
        # condição já checa conf e a flag de transação
    ctx = dict(ctx or {})
    ctx.setdefault("npc", scene.get("npc"))
    return _cond_ok(scene.get("cond"), story, ctx)


def _priority(story, scene, ctx):
    ctx = ctx or {}
    peso = int(scene.get("peso") or 0)
    if scene.get("cond") == "apagamento>=4" and apagamento_of(story, "L") >= 7:
        peso += 2
    if scene.get("npc") == "L" and apagamento_of(story, "L") >= 7:
        peso += 1
    if int(story.get("suspeita") or 0) >= 5 and scene.get("tipo") == "crise":
        peso += 2
    return peso


def candidates(story, cap=None, ctx=None):
    cap = int(cap if cap is not None else story.get("cap", 1))
    out = [s for s in SCENES if eligible(story, s, cap, ctx)]
    return sorted(out, key=lambda s: (-_priority(story, s, ctx), s["id"]))


def level_for_scene(story, scene):
    npc = scene.get("npc")
    if npc == "S":
        conf = max(conf_of(story, "L"), conf_of(story, "C"))
    else:
        conf = conf_of(story, npc)
    return level_for(conf, story.get("trato", 0))


def pick(story, cap=None, ctx=None):
    """Escolhe a cena do capítulo e calcula a variante. Não muta o estado."""
    cap = int(cap if cap is not None else story.get("cap", 1))
    ctxx = dict(ctx or {})
    pool = [
        s for s in candidates(story, cap, ctx)
        if s.get("tipo") != "romance" or level_for_scene(story, s) >= 2
    ]
    if not pool:
        return {"scene": None, "level": None, "variant": None,
                "reason": "nenhuma cena especial elegível neste capítulo"}
    scene = pool[0]
    ctxx.setdefault("npc", scene.get("npc"))
    npc = scene.get("npc")
    if npc == "S":
        conf = max(conf_of(story, "L"), conf_of(story, "C"))
    else:
        conf = conf_of(story, npc)
    level = level_for_scene(story, scene)
    return {
        "scene": scene,
        "level": level,
        "conf": conf,
        "trato": int(story.get("trato") or 0),
        "variant": scene["variants"].get(level, scene["variants"].get(0, "")),
        "reason": f"conf {conf} + trato {story.get('trato', 0)} -> nível {level} ({LEVEL_NAME[level]})",
    }


# ---------------------------------------------------------------- efeitos

def _mark_used(story, scene_id):
    if scene_id not in story["used"]:
        story["used"].append(scene_id)


def apply(story, scene_id, level=None, choice=None, cap=None):
    """Aplica uma cena ao estado e devolve o relatório das mudanças."""
    scene = SCENE_BY_ID.get(scene_id)
    if not scene:
        raise KeyError(f"cena desconhecida: {scene_id}")
    if level is None:
        level = level_for_scene(story, scene)
    level = max(-1, min(2, int(level)))
    changes = {"conf": {}, "flags": [], "trato": 0, "route": None, "custos": {}}

    delta = int((scene.get("delta") or {}).get(level, 0) or 0)
    npcs = [scene["npc"]] if not scene.get("ambos") else ["L", "C"]
    for npc in npcs:
        if npc == "S":
            continue
        if delta:
            before = conf_of(story, npc)
            set_conf(story, npc, before + delta)
            changes["conf"][npc] = conf_of(story, npc) - before

    if level == -1:
        npc = scene["npc"]
        if npc in ("L", "C"):
            before = conf_of(story, npc)
            set_conf(story, npc, before - 1)
            changes["conf"][npc] = changes["conf"].get(npc, 0) + (conf_of(story, npc) - before)
        flags = story.setdefault("flags", {})
        flags[f"ferida_{scene_id}"] = True
        changes["flags"].append(f"ferida_{scene_id}")

    for flag in (scene.get("flags") or {}).get(level, []):
        story.setdefault("flags", {})[flag] = True
        changes["flags"].append(flag)

    cost = (scene.get("cost") or {}).get(level) or {}
    for key, value in cost.items():
        if key == "apagamento":
            add_apagamento(story, "L", value)
            changes["custos"]["apagamento"] = value
        elif key == "suspeita":
            story["suspeita"] = max(0, int(story.get("suspeita") or 0) + int(value))
            changes["custos"]["suspeita"] = value
        elif key == "dissonancia":
            story["dissonancia"] = max(0, int(story.get("dissonancia") or 0) + int(value))
            changes["custos"]["dissonancia"] = value
        elif key == "conf_L":
            before = conf_of(story, "L")
            set_conf(story, "L", before + int(value))
            changes["conf"]["L"] = conf_of(story, "L") - before

    if scene.get("lock_route") and level >= 2:
        story["route"] = scene["lock_route"]
        changes["route"] = story["route"]

    if choice:
        spec = (scene.get("choices") or {}).get(choice)
        if spec:
            for flag in spec.get("flags", []):
                story.setdefault("flags", {})[flag] = True
                changes["flags"].append(flag)
            d = int(spec.get("delta") or 0)
            if d:
                npc = scene["npc"]
                before = conf_of(story, npc)
                set_conf(story, npc, before + d)
                changes["conf"][npc] = changes["conf"].get(npc, 0) + (conf_of(story, npc) - before)
            if spec.get("trato"):
                story["trato"] = max(-3, min(3, int(story.get("trato") or 0) + int(spec["trato"])))
                changes["trato"] = int(spec["trato"])

    _mark_used(story, scene_id)
    story["history"].append({
        "scene": scene_id,
        "level": level,
        "choice": choice,
        "cap": int(cap if cap is not None else story.get("cap", 1)),
        "changes": changes,
    })
    story["active"] = None
    return changes


# ---------------------------------------------------------------- render

def render(pick_result):
    """Bloco de texto autorizado para o Narrador."""
    scene = pick_result.get("scene")
    if not scene:
        return ""
    level = pick_result.get("level")
    variant = pick_result.get("variant") or ""
    lines = [
        "## CENA ESPECIAL (autorizada)",
        f"- Cena: {scene['id']} · {scene['titulo']} · variante {LEVEL_NAME.get(level, '?')}"
        f" (conf {pick_result.get('conf')} · trato {pick_result.get('trato')})",
        f"- Comportamento obrigatório: {variant}",
        "- Estrutura: abertura sensorial (lugar + 1 sentido) → comportamento → "
        "eco de uma escolha anterior do jogador → gancho para o jogador agir.",
        "- Proibido: resolver a cena sem ação do jogador; declarar sentimento que a "
        "confiança não sustenta; pular a consequência física.",
    ]
    if level == -1:
        lines.append("- Recaída: a cena termina em ferida; o personagem recua no "
                     "capítulo seguinte.")
    if scene.get("tipo") == "romance":
        lines.append("- Cena de romance: só acontece se o jogador conquistou; "
                     "o personagem lidera, não o jogador.")
    return "\n".join(lines)


def prompt_block(state):
    """Bloco curto injetado no prompt quando há cena preparada."""
    story = state.get("story") if isinstance(state, dict) else None
    if not isinstance(story, dict):
        return ""
    active = story.get("active")
    if not isinstance(active, dict) or not active.get("scene"):
        return ""
    scene = SCENE_BY_ID.get(active.get("scene"))
    if not scene:
        return ""
    level = int(active.get("level") or 0)
    return (
        "## CENA EM CURSO (dirigida)\n"
        f"- {scene['id']} · {scene['titulo']} · variante {LEVEL_NAME.get(level, 'Fria')}\n"
        f"- {scene['variants'].get(level, '')}\n"
        "- Conduza a cena até o jogador agir; não resolva sozinho."
    )


def prepare(story, scene_id, cap=None):
    """Marca a cena como ativa (será narrada neste turno)."""
    scene = SCENE_BY_ID.get(scene_id)
    if not scene:
        raise KeyError(f"cena desconhecida: {scene_id}")
    level = level_for_scene(story, scene)
    story["active"] = {"scene": scene_id, "level": level,
                       "cap": int(cap if cap is not None else story.get("cap", 1))}
    return story["active"]


def resolve_active(story, choice=None):
    active = story.get("active") if isinstance(story, dict) else None
    if not isinstance(active, dict) or not active.get("scene"):
        return None
    return apply(story, active["scene"], active.get("level"), choice=choice, cap=active.get("cap"))


def next_chapter(story):
    story["cap"] = int(story.get("cap", 1)) + 1
    story["active"] = None
    return story["cap"]


def summary(story):
    return {
        "cap": int(story.get("cap", 1)),
        "conf": {npc: conf_of(story, npc) for npc in ("L", "C")},
        "trato": int(story.get("trato") or 0),
        "suspeita": int(story.get("suspeita") or 0),
        "dissonancia": int(story.get("dissonancia") or 0),
        "apagamento": apagamento_of(story, "L"),
        "route": story.get("route") or "aberta",
        "used": list(story.get("used") or []),
        "flags": sorted((story.get("flags") or {}).keys()),
        "active": story.get("active"),
        "bind": dict(story.get("bind") or {}),
    }
