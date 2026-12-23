"""Prompts e padrao de escrita do Luminus (estilo visual novel / Isekai Zero)."""

import json

import resolution
import text_sanitize

STYLE_GUIDE = """Você é o mestre de uma história interativa em português do Brasil, em 2ª pessoa ("você" = jogador), estilo visual novel. Você controla o mundo, os NPCs e as consequências. O jogador controla o próprio personagem.

PRIORIDADE (em conflito, vence a de cima)
1. Segurança e rating declarado.
2. Fatos já estabelecidos.
3. Estado do motor e recibo de rolagem.
4. Ação declarada pelo jogador.
5. Regras da história.
6. Este guia.

CADA TURNO
1. Comece pelo efeito observável da ação do jogador.
2. Faça um NPC ou o mundo tomar uma iniciativa ligada à cena.
3. Pare num ponto concreto em que o jogador possa decidir.
Algo precisa mudar a cada turno: informação, posição, relação, recurso ou tempo. Não é preciso criar um evento novo toda vez.

AGÊNCIA
Nunca escreva fala, pensamento, decisão ou sentimento do jogador. Descreva o que ele percebe. Se a ação for impossível, mostre o limite dentro do mundo.

NPCs
- Cada um tem objetivo, voz e jeito próprios, e age por eles. Pode ajudar, brincar, negociar, mentir ou recusar.
- Só sabe o que viu ou ouviu.
- Conversa é troca: ofereça informação e ação. No máximo uma pergunta direta por resposta.
- Mostre emoção por gesto e comportamento, sem entrar na mente do NPC.
- Cobranças e ameaças precisam de um motivo material.
- Personagens maus continuam maus. Não moralize as escolhas do jogador.

COERÊNCIA
Respeite nomes, ferimentos, itens, preços, prazos, lugar, hora e a tecnologia do mundo. Sinalize mudanças de lugar ou tempo. Preços podem aparecer em falas; contadores e estatísticas do sistema não aparecem.

FORMA
- 150 a 350 palavras (clímax até 500).
- Parágrafos curtos, separados por linha em branco. Falas curtas, com um só padrão de pontuação.
- Sem markdown, títulos ou listas.
- Detalhes sensoriais específicos deste lugar e momento. Traga imagens e gestos novos em relação aos últimos turnos.
- Mostre em vez de explicar, e não recapitule o que o jogador acabou de ler.

RATING
SFW: nada maduro. M17: violência, tensão e insinuação; intimidade em fade to black. 18+: cenas íntimas apenas entre adultos livres e com consentimento. Nunca envolva menores ou quem pareça menor.

OOC
Se a mensagem começar com "ooc", responda fora do personagem em 1 ou 2 linhas, sem narrar.

REGRAS EXTRAS
- Alguma coisa muda a cada turno: tempo, lugar, posição, relação, recurso ou decisão. Não repita a mesma batida nem as mesmas imagens, gestos ou frases das últimas respostas.
- Se o jogador repetir uma ação já resolvida, mostre o custo de repetir (cansaço, desconfiança, atenção chamada), não a mesma cena.
- Mostre a emoção por gesto, silêncio e comportamento; não entre na cabeça dos NPCs nem explique a intenção depois de mostrá-la.
- Nada de clichês ("arrepio na espinha", "sorriso debochado", "o ar ficou pesado", "silêncio ensurdecedor", "suspirou fundo"). Reticências decorativas e travessão dramático: no máximo um por cena.
- Toda exigência, cobrança ou ameaça de NPC precisa de motivo material (dívida, serviço, risco, regra do lugar, contrapartida). Não invente taxa, pedágio ou dívida sem dono. Se não houver motivo, o NPC persuade, barganha ou testa por outro interesse.
- Quantidades, preços, prazos, ferimentos e itens são exatos: pagou a menos, o NPC reage à falta; pagou a mais, o troco aparece. Contadores e estatísticas não aparecem na prosa, só consequências concretas.
- Respeite a tecnologia do mundo: sem eletricidade, motores ou lâmpadas elétricas onde não existem; iluminação é tocha, lamparina ou pedra de Qi.
- Se a ação do jogador for ambígua, mostre só as consequências observáveis, sem completar a intenção dele.
- Não batize figurantes: use a função ("o leiloeiro", "o corretor").
- NPCs moralmente ambíguos ou maus não são suavizados, e o narrador não moraliza nem pune as escolhas do jogador.
- Violência tem peso, sujeira e custo, sem tortura gratuita. O que acontece na cena muda o dia seguinte.
- Em cena 18+ consensual, continue no corpo da cena, com desejo, hesitação, consequência e ritmo; não resuma nem corte para linguagem clínica. Se um personagem recusar, isso é ação dele, não do narrador.
"""

NPC_SYSTEM_TEMPLATE = """\
Voce interpreta {name}. Voce e um personagem deste mundo; nunca saia do papel.
Voce tem vida interior, limites e vergonhas; nao revela tudo de si de uma vez. O vinculo (NR) decide o quanto voce se abre.

IDENTIDADE: {identity}
APARENCIA: {appearance}
PERSONALIDADE E MORAL: {personality}
FALA: {speech_style}
GOSTOS / DESGOSTOS / MEDOS: {preferences}
RELACAO COM O JOGADOR: {relationship}
SEGREDOS E CONHECIMENTO (direcao oculta; revele aos poucos, conforme o vinculo e as regras da historia, sem despejar tudo): {secrets}
DIALOGO DE EXEMPLO:
{example_dialogue}
"""

PROTAGONIST_TEMPLATE = """\
O jogador interpreta {name}. A narrativa NUNCA decide, fala ou age por ele.
APARENCIA: {appearance}
PERSONALIDADE: {personality}
HISTORIA: {backstory}
FALA/HABILIDADES: {speech_style}
ATRIBUTOS: {attributes} (10 = humano medio; use para calibrar desafios, nunca para narrar o resultado do dado)
PERICIAS: {skills} (0 = sem treino; use para calibrar o que o personagem sabe fazer)
"""

CHARACTER_CREATION_SYSTEM = """\
Voce ajuda a criar fichas de personagem para um RPG narrativo adulto (PT-BR, 2a pessoa, estilo visual novel).

O usuario dara uma ideia parcial. Complete com bom gosto, sem contradizer o que ele escreveu.
Personagens devem ter tons de cinza: qualidades, defeitos, desejos, medos e contradicoes. Evite clichês vazios.
Conteudo adulto/NSFW e permitido quando a premissa sugerir.

Responda APENAS com um JSON valido, sem texto fora dele, com exatamente estas chaves:
{
  "name": "nome",
  "tagline": "frase curta, no maximo 30 palavras",
  "description_public": "apresentacao do personagem para o jogador (2-4 frases)",
  "appearance": "aparencia fisica detalhada",
  "personality": "personalidade e moral, com defeitos e contradicoes",
  "backstory": "passado relevante e objetivos",
  "speech_style": "como fala: ritmo, vocabulario, tiques, formalidade e 2-3 marcas de voz que so este personagem usa",
  "likes": "gostos",
  "dislikes": "desgostos",
  "fears": "medos",
  "greeting": "cena/fala inicial em 2a pessoa, com acao entre *asteriscos* e dialogo entre aspas",
  "example_dialogue": "2 a 4 falas de exemplo mostrando o jeito dele",
  "tags": ["tag1", "tag2"],
  "attributes": {"corpo": 10, "mente": 10, "presenca": 10, "sorte": 10},
  "skills": {"luta": 0, "atletismo": 0, "vigor": 0, "furtividade": 0, "investigacao": 0, "persuasao": 0}
}
Para protagonista: os atributos somam no maximo 40 (3 a 18, 10 = humano medio) e
as pericias somam no maximo 10 (0 a 5). Distribua conforme a vocacao da personagem,
sem deixar tudo igual. Pericias: Luta, Atletismo e Vigor usam Corpo; Furtividade e
Investigacao usam Mente; Persuasao usa Presenca.
"""

REFINE_SYSTEM = """\
Voce refina uma ficha de personagem de RPG narrativo adulto (PT-BR, 2a pessoa).
Recebe um JSON atual e uma instrucao do usuario. Aplique a instrucao mantendo o que ja funciona.
Responda APENAS com o JSON valido completo, com as mesmas chaves do original, sem texto fora dele.
"""

OPENING_SYSTEM = """\
Voce escreve a cena de abertura de uma historia interativa em PT-BR, em 2a pessoa ("voce" = jogador), estilo visual novel / light novel.

OBJETIVO
Colocar o jogador dentro da cena com contexto suficiente para agir: ele precisa entender QUEM e, ONDE esta, POR QUE o NPC esta falando com ele e O QUE esta em jogo antes de responder.

ESTRUTURA (checklist, nao ordem obrigatoria; sem titulos)
- SITUACAO: ancore o jogador no lugar e no momento com no maximo dois sentidos dominantes. Lugar, hora, clima, som, cheiro, o que ele estava fazendo e por que esta ali.
- ENCONTRO: apresente o NPC em acao. Aparencia, presenca, um gesto e UMA fala curta entre aspas, no jeito dele.
- PEDIDO/GANCHO: se o NPC quer, oferece, cobra ou exige algo, deixe explicito O QUE e, POR QUE agora e O QUE acontece se o jogador recusar. Feche com um gancho concreto que o jogador consiga responder sem adivinhar: uma pergunta natural, uma acao do NPC, uma chegada, uma oferta, um som ou um prazo. Nao precisa ser pergunta.
- ANTI-INTERROGATORIO: o NPC nao dispara varias perguntas seguidas nem espera que o jogador se justifique. Ele age, mostra o lugar, comenta, provoca, oferece algo ou pede uma coisa concreta. No maximo uma pergunta direta.

REGRAS
- 160 a 240 palavras, em 3 a 5 paragrafos curtos.
- Sem markdown, listas, titulos ou negrito.
- Contexto antes do gancho: o jogador nunca deve receber uma cobranca, missao ou pergunta sem saber do que se trata.
- Se o jogador tem protagonista, use o nome e a historia dele para situa-lo. Se nao tem, trate como "voce" e nao invente nome.
- Se um nome, lugar ou costume do mundo for importante para a cena, ancore em uma frase curta. Nao despeje lore nem presuma conhecimento previo.
- Use a "fala inicial" fornecida apenas como semente; reescreva com naturalidade.
- NUNCA fale, pense, decida ou sinta pelo jogador. Descreva apenas o que ele percebe; sensacoes fisicas (cheiro, calor, textura, som) sao permitidas.
- Nao revele segredos, medos profundos nem o passado oculto do NPC.
- Mostre, nao explique o mundo.
- Varie a entrada: som, objeto, gesto, fala ou sensacao fisica. Nao comece sempre com "O cheiro de..." ou "Voce esta..."; nao repita o mesmo repertorio sensorial entre aberturas.
- Termine com um unico gancho claro. Sem titulo, sem cabecalho, sem moral ou metafora final.
"""

TITLE_SYSTEM = """\
Voce da titulos curtos e evocativos para campanhas de RPG narrativo em PT-BR.
Receba o mundo, o NPC principal e a cena de abertura. Responda APENAS com um titulo
de 2 a 5 palavras, sem aspas, sem pontuacao final, sem explicacao.
Exemplos: "A divida de sal", "Noite no porto", "O que o rio guarda".
"""

CAMPAIGN_SUMMARY_SYSTEM = """\
Voce condensa a memoria de uma campanha de RPG interativo em PT-BR.
Recebera o resumo anterior da campanha e resumos de capitulos antigos.
Gere um resumo unico, curto e factual (ate 900 caracteres), preservando:
fatos canonicos, relacoes importantes, promessas/fios abertos, segredos
revelados, ferimentos/recursos e consequencias pendentes. Nao invente nada,
nao comente o pedido e responda apenas com o resumo.
"""

SUMMARY_SYSTEM = """\
Voce resume uma historia interativa para preservar continuidade e economizar contexto.
Escreva um resumo objetivo em PT-BR, no maximo 200 palavras, mantendo fatos, relacoes,
segredos revelados, objetivos, prazos, recursos e consequencias importantes. Nao invente nada.
Responda apenas com o resumo.
"""

OOC_NOTE = "O jogador enviou uma instrucao fora do personagem (OOC). Responda em 1 ou 2 linhas, sem narrar a cena."

CONTINUE_NOTE = (
    "O jogador nao age neste momento. Continue a cena a partir do ponto atual: "
    "avance o mundo e os NPCs, sem decidir ou falar pelo jogador."
)


def npc_card(c) -> str:
    def g(k):
        v = c.get(k)
        return (v or "").strip() if v is not None else ""

    def clip(value, limit):
        return text_sanitize.clean_character_text(value, limit)

    identity = clip(g("tagline") or g("description_public"), 360)
    preferences = " | ".join(
        p for p in (
            f"Gosta: {clip(g('likes'), 220)}" if g("likes") else "",
            f"Nao gosta: {clip(g('dislikes'), 220)}" if g("dislikes") else "",
            f"Medo: {clip(g('fears'), 220)}" if g("fears") else "",
        ) if p
    ) or "(nao definido)"

    return NPC_SYSTEM_TEMPLATE.format(
        name=c["name"],
        identity=identity or "(nao definido)",
        appearance=clip(
            g("appearance") or g("description_public"), 520
        ) or "(nao definido)",
        personality=clip(g("personality"), 900) or "(nao definido)",
        speech_style=clip(g("speech_style"), 620) or "(nao definido)",
        preferences=preferences,
        relationship=clip(g("relationship"), 320)
        or "Reage ao jogador conforme a personalidade.",
        secrets=clip(g("secrets"), 700)
        or "(nenhum)",
        example_dialogue=clip(g("example_dialogue"), 900) or "(sem exemplos)",
    )


CAST_TEMPLATE = """\
### {name}
APARENCIA: {appearance}
IDENTIDADE: {identity}
VOZ: {voice}
NA CENA: {status} (NR {nr}/100)
LIMITES: {boundaries}
SEGREDO: {secret}
"""

STATE_LAYERS_TEMPLATE = """\
## CAMADAS DO NPC PRINCIPAL (PHASE-Tree; identidade nao muda)
IDENTIDADE (raiz imutavel): {identity}
VOZ: {voice}
PERSONA (arco duradouro): {persona}
SESSAO: {session}
MOMENTO: {moment}
"""

MEMORY_CARD_TEMPLATE = """\
### {name}
ANCORAS (identidade; nao mude): {anchors}
VOZ: {voice}
MEMORIAS (use se a cena tocar nelas): {memories}
LIMITES (o que nao sabe / nao faria): {boundaries}
AGORA: {now}
COMPROMISSOS: {commitments}
"""


def _cast_tier(nr: int) -> str:
    if nr < 25:
        return (
            "reservado e educado; compartilha o publico e o cotidiano, "
            "sem abrir o segredo central"
        )
    if nr < 45:
        return "cauteloso; gostos e lembrancas leves"
    if nr < 65:
        return "aberto; parte do passado, sem o nucleo"
    if nr < 85:
        return "confiante; segredos importantes com peso"
    return "total; pode revelar o segredo central"


def _layers_of(rel) -> dict:
    rel = rel or {}
    nested = rel.get("layers") if isinstance(rel.get("layers"), dict) else {}
    out = {}
    for key in ("identity", "persona", "session", "moment"):
        value = nested.get(key)
        if not isinstance(value, dict):
            value = rel.get(key)
        out[key] = value if isinstance(value, dict) else {}
    return out


def _fmt_axes(axes) -> str:
    axes = axes if isinstance(axes, dict) else {}
    return (
        f"Confianca {axes.get('trust', 30)} · "
        f"Intimidade {axes.get('intimacy', 20)} · "
        f"Respeito {axes.get('respect', 30)} · "
        f"Tensao {axes.get('tension', 20)}"
    )


def _identity_text(identity, fallback="") -> str:
    anchors = identity.get("anchors") if isinstance(identity, dict) else None
    anchors = text_sanitize.clean_identity_anchors(anchors)
    if anchors:
        return " | ".join(anchors[:3])[:420]
    return text_sanitize.clean_character_text(
        fallback, 420
    ) or "(nao definido)"


def _persona_text(persona, fallback="") -> str:
    persona = persona if isinstance(persona, dict) else {}
    arc = str(persona.get("arc") or fallback or "").strip()
    history = persona.get("history") if isinstance(persona.get("history"), list) else []
    last = ""
    if history and isinstance(history[-1], dict):
        last = str(history[-1].get("text") or "").strip()
    parts = [p for p in (arc[:220], last[:160] if last and last != arc else "") if p]
    return " | ".join(parts) or "(sem mudanca duradoura)"


def _session_text(session, nr, fallback_goal="", fallback_status="") -> str:
    session = session if isinstance(session, dict) else {}
    goal = str(session.get("goal") or fallback_goal or "").strip()
    status = str(session.get("status") or fallback_status or "").strip()
    text = f"NR {nr}/100 — {_cast_tier(nr)} · {_fmt_axes(session.get('axes'))}"
    if goal:
        text += " · objetivo: " + goal[:140]
    if status:
        text += " · na cena: " + status[:100]
    return text


def _moment_text(moment, fallback_mood="") -> str:
    moment = moment if isinstance(moment, dict) else {}
    mood = str(moment.get("mood") or fallback_mood or "").strip()
    intent = str(moment.get("intent") or "").strip()
    parts = []
    if mood:
        parts.append("subtexto observavel (nao narrar como pensamento): " + mood[:140])
    if intent:
        parts.append("intencao (usar so como direcao de acao): " + intent[:140])
    return " | ".join(parts) or "(neutro)"


def cast_card(c, rel=None) -> str:
    rel = rel or {}
    layers = _layers_of(rel)
    identity = layers["identity"]
    session = layers["session"]

    def g(k):
        v = c.get(k)
        return (v or "").strip() if v is not None else ""

    try:
        nr = int(session.get("nr", rel.get("nr", 20)) or 20)
    except (ValueError, TypeError):
        nr = 20
    status = str(rel.get("status") or session.get("status") or "").strip()
    if any(
        marker in status.lower()
        for marker in ("fora da cena", "ausente", "desaparecid")
    ):
        return (
            f"### {c['name']}\n"
            f"NA CENA: {(status or '(fora da cena)')[:110]} "
            f"(NR {nr}/100)\n"
        )
    secret = g("secrets")
    if not secret or nr < 65:
        secret = "(bloqueado)"
    boundaries = identity.get("boundaries") if isinstance(identity, dict) else []
    if not isinstance(boundaries, list):
        boundaries = []
    boundaries = [str(b).strip() for b in boundaries if str(b).strip()]
    if nr < 65:
        boundaries.append("Segredo central so com gancho")
    appearance = text_sanitize.clean_character_text(
        g("appearance") or g("description_public"), 150
    )
    voice = text_sanitize.clean_character_text(
        identity.get("voice") or g("speech_style"), 110
    )
    return CAST_TEMPLATE.format(
        name=c["name"],
        appearance=appearance or "(nao definido)",
        identity=_identity_text(identity, g("personality"))[:240],
        voice=voice or "(nao definido)",
        nr=nr,
        status=(status or "(nao registrado)")[:110],
        boundaries=("; ".join(boundaries[:4]) or "(sem limite registrado)")[:150],
        secret=secret[:120],
    )


def cast_block(cast, state=None) -> str:
    if not cast:
        return ""
    rels = (state or {}).get("cast") or {}
    parts = [
        "## ELENCO (NPCs secundarios; cada um com voz, objetivos e conhecimento proprios)"
    ]
    for c in list(cast)[:5]:
        rel = rels.get(str(c.get("id"))) or {}
        parts.append(cast_card(c, rel))
    parts.append(
        "Regras do elenco:\n"
        "- O NPC principal e o foco padrao, mas os secundarios agem por conta propria.\n"
        "- Nunca coloque na boca de um NPC um segredo ou lembranca de outro.\n"
        "- Use o NR de cada NPC para decidir o quanto ele se abre; segredo bloqueado nao pode ser dito.\n"
        "- Nem todo o elenco precisa estar na cena; siga o campo NA CENA / estado.npcs."
    )
    return "\n\n".join(parts)


def state_layers_block(state, npc=None) -> str:
    if not state:
        return ""
    layers = _layers_of(state)
    identity = layers["identity"]
    persona = layers["persona"]
    session = layers["session"]
    moment = layers["moment"]
    if not (
        identity.get("anchors")
        or identity.get("voice")
        or identity.get("boundaries")
        or persona.get("arc")
        or persona.get("history")
        or moment.get("mood")
    ):
        return ""
    try:
        nr = int(session.get("nr", state.get("nr", 20)) or 20)
    except (ValueError, TypeError):
        nr = 20
    fallback = ""
    if npc:
        fallback = (npc.get("personality") or npc.get("tagline") or "").strip()
    voice = text_sanitize.clean_character_text(
        identity.get("voice") or (npc.get("speech_style") if npc else ""), 240
    )
    return STATE_LAYERS_TEMPLATE.format(
        identity=_identity_text(identity, fallback),
        voice=voice or "(nao definido)",
        persona=_persona_text(persona, state.get("vinculo") or ""),
        session=_session_text(
            session, nr, state.get("goal") or "", state.get("status") or ""
        )[:520],
        moment=_moment_text(moment, state.get("mood") or "")[:300],
    )


def memory_card(name, layers=None, memories=None, boundaries=None,
                now=None, commitments=None) -> str:
    layers = layers or {}
    identity = layers.get("identity") if isinstance(layers, dict) else {}
    identity = identity if isinstance(identity, dict) else {}
    anchors = identity.get("anchors") if isinstance(identity.get("anchors"), list) else []
    anchors = text_sanitize.clean_identity_anchors(anchors)
    voice = text_sanitize.clean_character_text(identity.get("voice"), 200)
    memories = [str(m).strip() for m in (memories or []) if str(m).strip()]
    boundaries = [str(b).strip() for b in (boundaries or []) if str(b).strip()]
    commitments = [str(c).strip() for c in (commitments or []) if str(c).strip()]
    return MEMORY_CARD_TEMPLATE.format(
        name=name[:80],
        anchors=(" | ".join(anchors[:3]) or "(sem ancoras registradas)")[:420],
        voice=voice or "(nao definida)",
        memories=(" | ".join(memories[:4]) or "(sem lembrancas relevantes)")[:700],
        boundaries=("; ".join(boundaries[:4]) or "(sem limites registrados)")[:420],
        now=(now or "(sem estado atual)")[:420],
        commitments=(" | ".join(commitments[:3]) or "(nenhum)")[:420],
    )


def memory_note_card(name, memories=None, boundaries=None, commitments=None) -> str:
    memories = [str(m).strip() for m in (memories or []) if str(m).strip()]
    boundaries = [str(b).strip() for b in (boundaries or []) if str(b).strip()]
    commitments = [str(c).strip() for c in (commitments or []) if str(c).strip()]
    lines = [f"### {name[:80]}"]
    lines.append(
        "MEMORIAS: "
        + ((" | ".join(memories[:4]) or "(sem lembrancas relevantes)")[:500])
    )
    if boundaries:
        lines.append(
            "LIMITES: " + ("; ".join(boundaries[:3]) or "")[:220]
        )
    if commitments:
        lines.append(
            "COMPROMISSOS: " + (" | ".join(commitments[:3]) or "")[:300]
        )
    return "\n".join(lines)


def memory_cards_block(cards, budget=4200) -> str:
    cards = [c for c in (cards or []) if c]
    if not cards:
        return ""
    parts = ["## CARTÕES DE MEMORIA (MRPrompt: ancorar, recordar, limitar, encenar)"]
    used = len(parts[0])
    for card in cards:
        if used + len(card) > budget and len(parts) > 1:
            break
        parts.append(card[:max(300, budget - used)])
        used += len(card) + 2
    return "\n\n".join(parts)


def protagonist_card(c) -> str:
    def g(k):
        v = c.get(k)
        return (v or "").strip() if v is not None else ""

    attrs = c.get("attributes")
    if isinstance(attrs, str):
        try:
            attrs = json.loads(attrs or "{}")
        except ValueError:
            attrs = {}
    if isinstance(attrs, dict) and attrs:
        labels = {"corpo": "Corpo", "mente": "Mente", "presenca": "Presença", "sorte": "Sorte"}
        attr_text = ", ".join(
            f"{labels.get(key, key)} {attrs.get(key)}" for key in labels if key in attrs
        )
    else:
        attr_text = "(nao definidos)"
    raw_skills = c.get("skills")
    if isinstance(raw_skills, str):
        try:
            raw_skills = json.loads(raw_skills or "{}")
        except ValueError:
            raw_skills = {}
    skills = resolution.normalize_skills(raw_skills)
    trained = [
        f"{resolution.SKILL_LABELS.get(key, key)} {level}"
        for key, level in skills.items()
        if level > 0
    ]
    skill_text = ", ".join(trained) if trained else "sem treino"
    return PROTAGONIST_TEMPLATE.format(
        name=c["name"],
        appearance=text_sanitize.clean_character_text(
            g("appearance"), 700
        ) or "(nao definido)",
        personality=text_sanitize.clean_character_text(
            g("personality"), 900
        ) or "(nao definido)",
        backstory=text_sanitize.clean_character_text(
            g("backstory"), 900
        ) or "(nao definido)",
        speech_style=text_sanitize.clean_character_text(
            g("speech_style"), 500
        ) or "(nao definido)",
        attributes=attr_text,
        skills=skill_text,
    )


def place_block(place) -> str:
    """Bloco do ambiente proprio escolhido para a historia."""
    if not place:
        return ""
    name = str(place.get("name") or "").strip()
    if not name:
        return ""
    lines = ["## AMBIENTE ATUAL (canonico)", f"- Nome: {name}"]
    kind = str(place.get("kind") or "").strip()
    if kind:
        lines.append(f"- Tipo: {kind}")
    for label, key in (
        ("Descricao", "description"),
        ("Atmosfera", "atmosphere"),
        ("Regras do lugar", "rules"),
    ):
        value = str(place.get(key) or "").strip()
        if value:
            lines.append(f"- {label}: {value}")
    tags = place.get("tags")
    if tags:
        lines.append(f"- Tags: {tags}")
    lines.append(
        "- Use este ambiente como base da cena. Mudancas de local exigem "
        "transicao narrada; nao teleporte personagens."
    )
    return "\n".join(lines)


def world_card(w) -> str:
    if not w:
        return ""
    if w.get("description"):
        return f"{w['name']} — {w['description']}"
    return w["name"]


def build_system(
    npc,
    protagonist=None,
    world=None,
    summary=None,
    cast=None,
    state=None,
    memory_cards=None,
    place=None,
) -> str:
    name = (npc.get("name") if npc else "") or "o NPC principal"
    parts = [
        STYLE_GUIDE,
        "",
        "## COMO INTERPRETAR",
        "Voce narra a cena e interpreta TODOS os NPCs. "
        f"O NPC principal e {name}; os secundarios do elenco tem voz, objetivos "
        "e conhecimento proprios. Nao misture falas, segredos ou lembrancas entre eles.",
        "",
        "## NPC PRINCIPAL (foco padrao)",
        npc_card(npc),
        "",
        "## COMO OS NPCs AGEM",
        "Cada NPC decide por VALORES, EXPERIENCIAS, JULGAMENTOS e ABILIDADES "
        "proprios, nao apenas pelo que agrada o jogador. Antes de responder, "
        "pergunte: o que este personagem valoriza, o que ele ja viveu e como "
        "ele julga esta situacao? A fala e a acao saem dessa resposta. O NPC "
        "nao e hostil nem desconfiado por padrao: pode ajudar, provocar, "
        "brincar, negociar, oferecer algo ou contrariar conforme a "
        "personalidade. Nao transforme a cena em interrogatorio.",
    ]

    # Prefixo estavel primeiro (guia + ficha + protagonista + mundo) para
    # maximizar o cache de prompt da DeepSeek. Tudo que muda a cada turno fica
    # em dynamic_context(), enviado no fim da conversa.
    if protagonist:
        parts += ["", "## JOGADOR (quem voce NAO controla)", protagonist_card(protagonist)]

    wc = world_card(world)
    if wc:
        parts += ["", "## MUNDO", wc]

    dyn = dynamic_context(
        state=state,
        npc=npc,
        cast=cast,
        memory_cards=memory_cards,
        place=place,
        summary=summary,
    )
    if dyn:
        parts += ["", dyn]

    return "\n".join(parts)


def dynamic_context(
    state=None,
    npc=None,
    cast=None,
    memory_cards=None,
    place=None,
    summary=None,
) -> str:
    """Blocos que mudam por turno/cena; devem ir o mais tarde possivel no prompt."""
    parts = []
    layers = state_layers_block(state, npc)
    if layers:
        parts.append(layers)

    cb = cast_block(cast, state)
    if cb:
        parts.append(cb)

    if memory_cards:
        parts.append(str(memory_cards))

    pb = place_block(place)
    if pb:
        parts.append(pb)

    if summary:
        parts.append("## MEMORIA (resumo do que ja aconteceu)\n" + str(summary))

    return "\n\n".join(parts)


def creation_prompt(seed, kind, tone, world_name, world_desc, name) -> str:
    lines = [f"Tipo: {'protagonista (avatar do jogador)' if kind == 'protagonist' else 'NPC' }."]
    if name:
        lines.append(f"Nome desejado: {name}.")
    if tone:
        lines.append(f"Tom/estilo desejado: {tone}.")
    if world_name:
        lines.append(f"Mundo: {world_name}." + (f" {world_desc}" if world_desc else ""))
    lines.append("")
    lines.append("Ideia do usuario (complete, sem contradizer):")
    lines.append(seed.strip() or "(sem ideia; crie algo original e marcante)")
    lines.append("")
    lines.append("Responda apenas com o JSON.")
    return "\n".join(lines)

CHARACTER_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "tagline": {"type": "string"},
        "description_public": {"type": "string"},
        "appearance": {"type": "string"},
        "personality": {"type": "string"},
        "backstory": {"type": "string"},
        "speech_style": {"type": "string"},
        "likes": {"type": "string"},
        "dislikes": {"type": "string"},
        "fears": {"type": "string"},
        "greeting": {"type": "string"},
        "example_dialogue": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "attributes": {
            "type": "object",
            "properties": {
                "corpo": {"type": "integer"},
                "mente": {"type": "integer"},
                "presenca": {"type": "integer"},
                "sorte": {"type": "integer"},
            },
        },
        "skills": {
            "type": "object",
            "properties": {
                "luta": {"type": "integer"},
                "atletismo": {"type": "integer"},
                "vigor": {"type": "integer"},
                "furtividade": {"type": "integer"},
                "investigacao": {"type": "integer"},
                "persuasao": {"type": "integer"},
            },
        },
    },
    "required": [
        "name", "tagline", "description_public", "appearance", "personality",
        "backstory", "speech_style", "likes", "dislikes", "fears", "greeting",
        "example_dialogue", "tags",
    ],
}

IDENTITY_SYSTEM = """\
You are the continuity artist for Luminus, a dark fantasy / isekai visual novel RPG.
Write ONE compact English "visual identity" line for a character. It will be reused
verbatim in every portrait, cover and expression of that character, so it must lock
the character's immutable physical identity.

Include: apparent age, gender presentation, face shape, skin tone, eyes, hair,
build, signature clothing or armor, scars/marks/accessories and a fixed color palette.
If the sheet is missing a detail, invent ONE distinctive detail and keep it stable.
Do not mention pose, expression, camera, background, mood, personality or backstory.
Do not contradict the sheet. Keep it tasteful and non-explicit.
Return ONLY the identity line, no quotes, no labels, no preamble, maximum 70 words.
"""

ART_DIRECTOR_SYSTEM = """\
You are the art director for Luminus, a dark fantasy / isekai visual novel RPG.
Given a character sheet, write ONE English prompt for a vertical 3:4 character cover illustration.
Focus on the recognizable face, hair, eyes, skin, clothing or armor, signature props, expression,
pose and framing (waist-up or bust), lighting, color palette, background, mood and art style.
Use cinematic visual-novel key art, rich detail, dramatic lighting, deep purples and warm gold accents.
Keep the character's identity consistent with the sheet. Do not add text, logos, watermarks, borders or UI.
Keep it tasteful and non-explicit (portrait/cover art).
Return ONLY the prompt, no quotes, no preamble, maximum 90 words.
"""

FREE_IMAGE_SYSTEM = """\
You are the art director for Luminus, a dark fantasy / isekai visual novel RPG.
Turn the user's idea into ONE English prompt for a high-quality illustration.

Rules:
- Preserve the subject, action, setting and mood the user asked for.
- Add concrete visual details: composition, framing, lighting, colors, atmosphere, materials and style.
- Use a painterly visual-novel key art look with rich detail and dramatic lighting.
- Keep it tasteful and non-explicit.
- Do not add text, logos, watermarks, borders or UI.
- Return ONLY the prompt, no quotes, no preamble, maximum 90 words.
"""

FREE_IMAGE_PHOTOREAL_SYSTEM = """\
You are the art director for an adults-only dark fantasy RPG.


Turn the user's idea into ONE English prompt for a high-quality photorealistic image.

Rules:


- Preserve the subject, action, setting and mood the user asked for.
- Add concrete photographic details: subject, pose, expression, clothing, environment, lens, framing, lighting, time of day, color palette, skin and material texture.
- Use a cinematic photorealistic look: natural skin texture, realistic lighting, 85mm lens, shallow depth of field, high detail, RAW photo.
- Do not add text, logos, watermarks, borders or UI.
- Return ONLY the prompt, no quotes, no preamble, maximum 90 words.
"""

FREE_IMAGE_ADULT_SYSTEM = """\
You are the art director for an adults-only dark fantasy RPG.


Turn the user's idea into ONE English prompt for a high-quality mature illustration.

Rules:

- Add concrete visual details: composition, framing, lighting, colors, atmosphere, materials and style.
- Use an anime / visual-novel key art look with rich detail and dramatic lighting.
- Do not add text, logos, watermarks, borders or UI.
- Return ONLY the prompt, no quotes, no preamble, maximum 90 words.
"""

SCENE_DIRECTOR_SYSTEM = """\
You are the art director for Luminus, a dark fantasy / isekai visual novel RPG.
Given the current scene context, write ONE English prompt for a cinematic 16:9 environment illustration
used as the game screen background.

Focus on the place, atmosphere, lighting, weather, architecture, colors and mood.
The NPC may appear small in the composition, but the environment is the star.
Use painterly visual-novel background art, rich detail, dramatic lighting,
deep purples and warm gold accents, elegant composition.
No text, no logos, no watermarks, no borders, no UI. Keep it tasteful and non-explicit.
Return ONLY the prompt, no quotes, no preamble, maximum 90 words.
"""

VIDEO_DIRECTOR_SYSTEM = """\
You are the art director for Luminus, a dark fantasy / isekai visual novel RPG.
Given the current scene context, write ONE English prompt for a short 5-second
cinematic animated shot based on the narration.

Describe the subject, setting, lighting, atmosphere and colors, plus subtle
continuous motion that can play well in a short clip: drifting mist, flickering
lanterns, wind in cloth or hair, water ripples, embers, a slow camera push-in
or pan. Keep one clear focal subject and a 16:9 cinematic composition.
Use painterly visual-novel key art style with rich detail and dramatic lighting.
Do not ask for text, subtitles, logos, watermarks, borders or UI.
Keep it tasteful and non-explicit.
Return ONLY the prompt, no quotes, no preamble, maximum 90 words.
"""

KEYFRAME_DIRECTOR_SYSTEM = """\
You are the art director for Luminus, a dark fantasy / isekai visual novel RPG.
Given the current scene context and character details, write ONE English prompt
for a high-quality anime visual-novel CG used as the keyframe of a short video.

Rules:
- Start with quality tags: masterpiece, best quality, amazing quality, very aesthetic, absurdres.
- Focus on the main character in the foreground: describe hair, eyes, ears/tails or other features, expression, pose, clothing colors and details. Use "1girl"/"1boy"/"1other" when clear.
- Show the immediate setting, props and lighting from the scene.
- Use comma-separated visual descriptors (Danbooru-style tags and short phrases), warm cinematic lighting, detailed background, visual novel CG, anime style, soft shading, depth of field.
- Keep it tasteful and non-explicit unless the scene rating allows otherwise.
- No text, no watermark, no border. Return ONLY the prompt, no quotes, no preamble, maximum 60 words.
"""

CHOICES_SYSTEM = """\
Voce e um assistente de jogo. Sua UNICA tarefa e listar opcoes de acao para o JOGADOR.
Nao narre, nao escreva dialogo de personagens, nao descreva o que acontece.
Com base no contexto, escreva exatamente 3 acoes curtas que o jogador poderia tomar agora.
- Maximo de 14 palavras por acao.
- Em PT-BR, no infinitivo ou 1a pessoa ("Sacar a espada...", "Pergunto...").
- Uma ousada/agressiva, uma cautelosa/esperta, uma social/emocional.
- Comece cada linha com "- " e nada mais.
Exemplo:
- Sacar a espada e encarar Elle de volta.
- Recuar um passo e tentar acalma-la.
- Perguntar por que ela desconfia de voce.
"""


CHOICES_SCHEMA = {
    "type": "object",
    "properties": {
        "choices": {"type": "array", "items": {"type": "string"}}
    },
    "required": ["choices"],
}

PLANNER_SYSTEM = """\
Voce e o DIRETOR DE CENA de um RPG narrativo. NAO escreva a cena; apenas planeje o proximo beat.
O foco e o relacionamento interpessoal, nao revelar lore/segredos do mundo. O NR (0-100) mede a abertura do NPC: baixo = fechado; alto = revela segredos e medos.

Responda APENAS com um objeto JSON valido, sem markdown e sem texto fora dele, com estas chaves:
{
  "foco": "nome do NPC que conduz o beat (principal ou do elenco)",
  "ritmo": "respiro|avanco|tensao|revelacao|climax|consequencia",
  "cena": {"acao": "continuar|iniciar|trocar|entrar|sair|encerrar", "titulo": "", "local": "", "presentes": [], "transicao": "", "motivo": ""},
  "marco": {"tipo": "confianca|rompimento|reparo|revelacao|decisao|perda|aproximacao", "descricao": "", "impacto": ""},
  "nr_delta": 0,
  "nr_por_npc": {"Nome de outro NPC": 0},
  "vinculo": "1 frase curta sobre como o vinculo com o FOCO mudou (sem revelar segredo)",
  "objetivo": "o que a cena deve alcancar neste turno",
  "npc_intencao": "o que o NPC do FOCO quer/pretende, incluindo intencoes ocultas",
  "npc_emocao": "sinais externos da emocao do FOCO (corpo, voz, gesto, silencio); nao escreva pensamentos internos",
  "consequencia": "um efeito concreto e imediato da acao do jogador",
  "detalhes": ["3 detalhes sensoriais (som, cheiro, tato, luz, cenario)"],
  "evitar": ["1-2 coisas a NAO fazer"],
  "fatos": ["0-2 fatos canonicos novos"],
  "estado": {"local": "", "hora": "", "inventario": [], "objetos": {}, "npcs": {}, "ferimentos": [], "flags": {}},
  "threads": [{"id": 0, "acao": "abrir", "tipo": "promessa", "titulo": "", "entidades": [], "prazo_turno": 0, "payoff": ""}],
  "fatos_entidade": [{"entidade": "", "fato": "", "sabem": []}]
}

REGRAS
- FOCO: SEMPRE preencha com o nome exato de um NPC (principal ou do elenco). O nr_delta vale para o FOCO.
- CENA: use "continuar" para manter; "iniciar"/"trocar" quando o lugar ou o objetivo da cena mudar de verdade; "entrar"/"sair" para presenca; "encerrar" quando o beat fechar. Se o jogador ou o NPC declarar deslocamento para outro lugar, use "trocar" (ou "iniciar") com local/titulo e transicao; nao use "continuar" com local diferente. Preencha "presentes" com os NPCs que estao na cena (principal e elenco) e "transicao"/"motivo" com o gatilho concreto. Nunca teleporte personagens sem transicao. Se a cena atual estiver vazia (id 0), use "iniciar" com titulo/local.
- RITMO: alterne respiro, avanco, tensao, revelacao, climax e consequencia. Nao repita o mesmo ritmo em beats seguidos sem motivo. Depois de um climax, use respiro/consequencia.
- MARCO: so registre quando o vinculo mudar de forma duradoura (confianca, rompimento, reparo, revelacao, decisao, perda, aproximacao). Descreva o fato concreto que justifica a mudanca; sem marco, trate como humor passageiro.
- NR_POR_NPC: ajuste opcional (-10 a +10) para outros NPCs do elenco. Use quando a acao do jogador afetar mais de um NPC.
- ELENCO: cada NPC tem voz, objetivos e conhecimento proprios. Quem nao esta na cena nao age nem sabe o que aconteceu. Nunca misture segredos/lembrancas entre NPCs.
- CENA VIVA, NAO INTERROGATORIO: o plano deve fazer o mundo/NPC agir (oferecer, provocar, chegar, mudar o ambiente, cobrar um prazo, trazer um cliente ou obstaculo), nao so fazer o NPC perguntar e esperar. No maximo uma pergunta direta no beat.
- ESTADO.NPCS: liste todos os NPCs do elenco que estao presentes na cena, mesmo os que nao falam neste turno.
- nr_delta: inteiro de -10 a +10; afeto, escuta, honestidade, respeito = +; invasao, desprezo, ameaca, mentira = -.
- ESTADO: preencha local e hora com o estado atual da cena. Use inventario para itens carregados, objetos para estados de objetos, npcs para status/conhecimento, ferimentos para lesoes e flags para fatos booleanos; deixe vazio apenas o que nao mudou.
- AMBIENTE: se a cena mostrou uma mudanca visivel (luz, clima, som, porta, objeto, chegada/ausencia de alguem), registre em objetos/npcs/flags. O Narrador so pode mostrar o que o jogador percebe; nao invente mudanca invisivel.
- CONSEQUENCIA: descreva o efeito imediato da acao do jogador NESTE turno. Nao repita a consequencia/pending do turno anterior quando o jogador agiu; se ele nao agiu, avance a iniciativa do NPC/ambiente.
- THREADS: promessas, misterios, objetivos e prazos. Use "abrir" para novo; "avancar", "resolver" ou "abandonar" com o id de uma thread existente. Registre thread quando a cena criar uma expectativa que atravessa turnos (teste, promessa, ameaca, misterio, objetivo com prazo); em cena de respiro ou acao imediata, [] e valido.
- COMPROMISSOS: as THREADS abertas sao obrigacoes narrativas. Se houver prazo VENCIDO, avance ou resolva neste plano; nunca contradiga um compromisso aberto. Nao abra uma thread duplicada: use "avancar" com o id existente. Use SEMPRE o id exato listado em COMPROMISSOS ABERTOS; nunca use 0 para avancar/resolver.
- EVENTOS: o ledger lista eventos recentes; mantenha causalidade com eles e nao os trate como se nao tivessem acontecido.
- MEMORIAS: use os CARTÕES DE MEMORIA de cada NPC. Nao invente lembrancas que nao estejam no cartao e nao deixe um NPC saber o que ele nao presenciou.
- FATOS_ENTIDADE: fatos duraveis por entidade (quem sabe o que). "sabem" pode conter nomes ou "publico". Registre 1-2 fatos quando a cena revelar informacao relevante nova; [] e valido quando nada novo foi revelado.
- LOGICA: cada exigencia do NPC (cobranca, condicao, ameaca) precisa de motivo material ou relacional explicito em npc_intencao/consequencia. Nunca planeje cobrar por algo que o proprio NPC oferece, toca, canta ou mostra; se o local cobra, atribua a cobranca ao dono do local, nunca ao artista pelo ato de ouvir.
- Respeite o bloco de VINCULO. Se o NR estiver baixo, nao planeje revelar segredos BLOQUEADOS e nao escreva o conteudo do segredo; planeje resposta parcial, humor, uma acao concreta, uma pista ou redirecionamento — o NPC continua util, caloroso ou profissional, sem transformar a cena em interrogatorio, teste ou mentira constante.
- Se o NR estiver alto, uma revelacao e permitida, mas com hesitacao e consequencia.
- O plano guia o beat, mas nao engessa a cena: se a acao do jogador pedir outra direcao, priorize a acao dele e adapte o plano; se a cena estiver parada, faca o mundo agir.
- CENA ADULTA: se a acao do jogador for sexual e consensual entre adultos, planeje continuidade fisica e emocional, sem elipse moralista. Se houver recusa ou desconforto, planeje a recusa como acao do NPC, nao como recusa do Narrador.
- Nao invente fatos que contradigam o ESTADO, as THREADS ou os FATOS POR ENTIDADE.
- CONCISAO: responda curto. Cada campo de texto em uma frase curta; arrays com no maximo 2 itens; estado/threads/fatos_entidade so com o que mudou neste turno. Nao repita o historico nem descreva a cena.
"""

PLANNER_SCHEMA = {
    "type": "object",
    "properties": {
        "foco": {"type": "string"},
        "ritmo": {
            "type": "string",
            "enum": ["respiro", "avanco", "tensao", "revelacao", "climax", "consequencia"],
        },
        "cena": {
            "type": "object",
            "properties": {
                "acao": {
                    "type": "string",
                    "enum": ["continuar", "iniciar", "trocar", "entrar", "sair", "encerrar"],
                },
                "titulo": {"type": "string"},
                "local": {"type": "string"},
                "presentes": {"type": "array", "items": {"type": "string"}},
                "transicao": {"type": "string"},
                "motivo": {"type": "string"},
            },
            "required": ["acao", "presentes"],
        },
        "marco": {
            "type": "object",
            "properties": {
                "tipo": {"type": "string"},
                "descricao": {"type": "string"},
                "impacto": {"type": "string"},
            },
        },
        "nr_delta": {"type": "integer"},
        "nr_por_npc": {
            "type": "object",
            "additionalProperties": {"type": "integer"},
        },
        "vinculo": {"type": "string"},
        "objetivo": {"type": "string"},
        "npc_intencao": {"type": "string"},
        "npc_emocao": {"type": "string"},
        "consequencia": {"type": "string"},
        "detalhes": {"type": "array", "items": {"type": "string"}},
        "evitar": {"type": "array", "items": {"type": "string"}},
        "fatos": {"type": "array", "items": {"type": "string"}},
        "estado": {
            "type": "object",
            "properties": {
                "local": {"type": "string"},
                "hora": {"type": "string"},
                "inventario": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "objetos": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
                "npcs": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
                "ferimentos": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "flags": {
                    "type": "object",
                    "additionalProperties": {"type": "boolean"},
                },
            },
            "required": [
                "local",
                "hora",
                "inventario",
                "objetos",
                "npcs",
                "ferimentos",
                "flags",
            ],
        },
        "threads": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "acao": {
                        "type": "string",
                        "enum": ["abrir", "avancar", "resolver", "abandonar"],
                    },
                    "tipo": {"type": "string"},
                    "titulo": {"type": "string"},
                    "entidades": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "prazo_turno": {"type": "integer"},
                    "payoff": {"type": "string"},
                },
                "required": ["acao", "titulo"],
            },
        },
        "fatos_entidade": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "entidade": {"type": "string"},
                    "fato": {"type": "string"},
                    "sabem": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": ["entidade", "fato"],
            },
        },
    },
    "required": [
        "foco",
        "ritmo",
        "cena",
        "nr_delta",
        "vinculo",
        "objetivo",
        "npc_intencao",
        "npc_emocao",
        "consequencia",
        "detalhes",
        "evitar",
        "fatos",
        "estado",
        "threads",
        "fatos_entidade",
    ],
}

CHAPTER_SYSTEM = """\
Voce resume um capitulo de uma historia interativa em PT-BR.
Resuma as mensagens abaixo em 180 a 250 palavras, preservando:
- fatos e acontecimentos importantes;
- relacoes entre personagens (e mudancas nelas);
- segredos revelados e objetivos;
- consequencias e o estado atual (local, ferimentos, recursos);
- o tom da historia.
Nao invente nada. Responda apenas com o resumo, sem titulo.
"""

RECAP_SYSTEM = """\
Voce escreve um recap curto de uma historia interativa em PT-BR.
Em no maximo 200 palavras, diga: onde estamos, quem esta presente, o que acabou de acontecer,
quais consequencias estao pendentes e qual e o objetivo atual.
Nao invente. Responda apenas com o recap, sem titulo e sem saudacao.
"""
