# Luminus — Documentação Completa do Sistema

> **Para que serve este arquivo:** é a referência consolidada do Luminus para
> uma pessoa (ou um Claude) entender o que o sistema é, como está definido,
> quais regras não podem ser quebradas e onde cada coisa vive, antes de propor
> ou implementar melhorias.
>
> **Última atualização:** 23/12/2026.
> **Base:** repositório local do projeto, commits até `e24c181` +
> alterações locais recentes (modo celular, sincronização,
> Destino, relatório de sessão, KAGESEKAI etc.).
> Documentos complementares: `COMO_FUNCIONA_O_SISTEMA.md` (visão geral),
> `PROMPT_DO_JOGO.md` (prompt completo), `PROMPT_NARRADOR_v2.md`,
> `MELHORIAS_DESIGN.md` (direção de design), `AVALIACAO_NARRADOR.md`,
> `PLANO_KAGESEKAI.md`, `PLANO_MODO_CELULAR.md`, `ALTERACOES_*.md`.
>
> **Segredos:** este documento lista nomes de variáveis de ambiente, nunca
> valores. `server/.env` contém chaves reais e não deve ser exposto.

---

## 1. O que é o Luminus

Luminus é um **RPG narrativo / visual novel** rodado localmente:

- **App Flutter** (Android/Web) — cliente do jogo.
- **Servidor FastAPI em Python** (`server/`, `127.0.0.1:5111` na LAN) — motor
  do jogo, persistência e integrações.
- **Narrador LLM via API DeepSeek** (`deepseek-flash`; Ollama/llama.cpp locais
  existem como alternativas, mas o fluxo atual força DeepSeek).
- **Motor d20 determinístico** no servidor: o motor resolve, o Narrador narra.
- **Imagem/vídeo** via ComfyUI em pool de GPUs (Flux / Animagine XL / Lustify
  SDXL / LTX-Video).
- **Voz** via VoxCPM2 em serviço separado (`tts_lab/vox_server.py`, porta 3905),
  com fallbacks opcionais (Kokoro, XTTS, Piper, VoiceStudio).
- **Modo celular (fallback automático)**: se o PC não responder, o próprio APK
  sobe um servidor Python local com o mesmo motor, usando DeepSeek direto,
  desligando recursos de GPU, e sincroniza o progresso com o PC quando ele
  volta.

O jogo é em **português do Brasil** (prompts, rótulos, intenções e UI).

---

## 2. Princípios de design e regras invioláveis

Do skill `luminus-rpg` e de `MELHORIAS_DESIGN.md`:

1. **O motor resolve; o Narrador narra.** A rolagem é calculada em
   `server/resolution.py` e enviada ao LLM como resultado autorizado. O modelo
   nunca inventa nem reescreve o resultado.
2. **Dado é drama, não planilha.** O d20 aparece só quando há risco; ação
   trivial não rola. Sem XP, grind, paredes de stats, lojas ou economia
   especulativa (o "mana" existe como relíquia de UI/API, não como mecânica de
   retenção).
3. **A ficha aparece quando importa.** Atributos e modificadores existem para
   dar agência sem poluir a leitura. A ficha mostra o cálculo; o recibo do dado
   mostra o total.
4. **Determinismo.** Seed da sessão `luminus-{sid}-{int(created_at)}`
   (`resolution.seed_for_session`); cada rolagem usa
   `"{seed}:{turn}:{seq}:{intent}"` (`resolution.resolve`) e o Destino usa
   `"{receipt.seed}:destino:{chapter}"` (`resolution.reroll`). O cliente só
   anima, nunca sorteia.
5. **PT-BR** em nomes de intenções, rótulos e consequências.
6. **Persistência é estado de sessão.** Ficha, inventário, ferimentos, fios e
   memória vivem no `sessions.ledger` (JSON), em `message_states` e nas tabelas
   SQLite; nunca só na memória.
7. **Regra de ouro do design:** o servidor rola; o cliente só encena. A prosa
   nunca contradiz o recibo.
8. **Cena primeiro, chat depois.** A tela padrão é a cena (modos cena/leitura/
   mesa), não uma lista de mensagens.
9. **Zero digitação obrigatória.** Dá para jogar com escolhas e verbos rápidos.
10. **Latência escondida pelo ritual.** Animações (dado, máquina de escrever)
    cobrem planejamento/geração.
11. **Nada de loja/mana/streak/energia** como objetivo de retenção.
12. **P0 antes de P1.** Expor o que já existe antes de inventar sistemas novos.

Checklist antes de alterar regra/ficha (`skill luminus-rpg`):

- A mudança mantém o motor como fonte da verdade? O LLM só recebe o recibo?
- Atributos só mudam no personagem; buffs/ferimentos são camada situacional?
- A ficha/recibo mostra o cálculo (atributo + sorte + situação)?
- Ação trivial continua sem rolagem?
- Estado novo é persistido no ledger/SQLite e sobrevive a reload?
- Migração usa `db._ensure_column` e não quebra bancos existentes?
- Testes: `cd server && .venv/bin/python -m unittest test_resolution` e
  `cd app && flutter test`.
- UI em PT-BR, sem paredes de números; o dado continua sendo o momento de tensão.

Armadilhas a evitar: editar atributo base para simular item/buff; guardar valor
derivado como verdade; empilhar percentuais; conteúdo mecânico hardcoded sem id
+ efeito declarativo; save sem migração; escolha sem consequência ou fio sem
progresso persistido. **Não importar** do RPG genérico: curvas de XP, fórmulas
de dano, slots de equipamento, economia/shops, combate por turnos obrigatório,
AI de combate, bindings Godot/Unity, Yarn/Ink.

---

## 3. Arquitetura em uma tela

```text
┌────────────────────────── App Flutter (Android / Web) ──────────────────────┐
│ Splash → Bootstrap → HomeShell (Início, Histórias, Personagens, Estúdio,    │
│ Luxile, Ajustes) → ChatScreen (visual novel), formulários, galeria...       │
│ lib/api.dart: cliente HTTP (JSON + NDJSON), descoberta UDP do PC            │
│ lib/mobile_mode_io.dart: fallback automático com serious_python + flutter_tts│
└───────────────┬───────────────────────────────────────────┬─────────────────┘
                │ HTTP 127.0.0.1:5111 (fallback)             │ HTTP <IP-PC>:5111
                ▼                                           ▼
┌────────────── Modo celular (APK) ────────────┐  ┌────────── Servidor PC ──────────┐
│ serious_python (CPython 3.13 embutido)       │  │ FastAPI + uvicorn :5111         │
│ mobile/mobile_main.py (http.server stdlib)   │  │ server/main.py (~126 rotas)     │
│ mobile/shim/: fastapi/pydantic/art/tts/...   │  │ server/{prompts,aux,resolution, │
│ Mesmo motor de server/*.py                   │  │ guard,quality,llm,db,...}.py    │
│ SQLite local (data.db em app-support/data)   │  │ SQLite server/data.db           │
│ DeepSeek direto (chave em Ajustes)           │  │ DeepSeek API (deepseek-flash)   │
│ /art local (imagens sincronizadas do PC)     │  │ ComfyUI GPUs 0/2/3 (imagem/vídeo)│
│ Sem GPU: arte/vídeo/Luxile/TTS servidor off  │  │ VoxCPM2 :3905 (GPU 1, voz)      │
│ TTS nativo Android (flutter_tts)             │  │ /api/sync/export e /api/sync/push│
└──────────────────────────────────────────────┘  └─────────────────────────────────┘
                ▲                                           │
                └──────────── /api/sync/* (pull/push) ──────┘
                      sync.py: `sync_id` UUID + merge/branch + mídia /art
```

Portas e descoberta:

- API do jogo: `:5111` (TCP). Descoberta UDP: `:5112` (responde
  `LUMINUS:<porta>` a `LUMINUS_DISCOVER`).
- APK/web: `http://<IP>:8000` (`dist/`).
- VoxCPM2: `:3905` (pool pode usar workers em `:3907` etc., `tts_lab/vox_pool.json`).
- ComfyUI workers: `:8189` (GPU0), `:8188` (GPU2), `:8191` (GPU3).
- Ollama (quando não forçado DeepSeek): `:11434` principal, `:11435` utilitário.

---

## 4. Mapa do repositório

```text
luminus/
├── app/                          App Flutter
│   ├── lib/
│   │   ├── main.dart             boot, descoberta do PC, fallback celular, sync pendente
│   │   ├── api.dart              ApiClient (tipos + ~todas as chamadas HTTP, chatStream NDJSON)
│   │   ├── mobile_mode*.dart     fallback automático (conditional import io/stub)
│   │   ├── destiny.dart          regras de UI do Destino (rerrolagem)
│   │   ├── story_text.dart       sanitização/estilo de texto de história
│   │   ├── theme.dart            tema visual
│   │   ├── deeplink.dart         deep link luminus://chats/...
│   │   ├── updater*.dart         atualização do APK
│   │   ├── local_files*.dart     export/import de JSON (world packs)
│   │   ├── net/udp_discovery*.dart descoberta do PC na rede
│   │   ├── screens/              telas (ver seção 8)
│   │   └── widgets/              dice_roll, fx, game_icon, ornate_frame,
│   │                             scene_video_dialog, session_report, typewriter_text
│   ├── test/                     testes Flutter (14 testes)
│   ├── android/                  Gradle (minSdk >= 23; serious_python)
│   ├── pubspec.yaml              deps: http, shared_preferences, audioplayers,
│   │                             flutter_svg, video_player, serious_python, flutter_tts
│   └── web/                      versão web (Pyodide não usada; fallback só nativo)
├── server/                       Backend Python
│   ├── main.py                   FastAPI, ~126 rotas, pipeline do chat
│   ├── prompts.py                todos os prompts (STYLE_GUIDE etc.)
│   ├── aux.py                    estado/ledger, relações, fases, knowledge block
│   ├── resolution.py             motor d20, atributos, perícias, inventário, ferimentos
│   ├── llm.py                    DeepSeek/Ollama/llama.cpp, streaming, uso/custo
│   ├── gpu_guard.py              vigia de GPUs e tiers de modelo
│   ├── quality.py                pós-processamento determinístico do texto
│   ├── guard.py                  gate pós-geração (anti-puppeting/vazamento)
│   ├── repetition.py             anti-repetição
│   ├── knowledge.py              extração de fatos (entity_facts)
│   ├── commitments.py            threads/compromissos narrativos
│   ├── consistency.py            checagem de coerência via LLM
│   ├── offscreen.py              vida de NPCs fora de cena
│   ├── world_voices.py           cartas/boatos/relatos com conhecimento limitado
│   ├── story_scenes.py           cenas de vínculo (Kage Sekai pessoal)
│   ├── npc_forge.py              criação profunda de NPC (Pensador→Juiz→Síntese)
│   ├── assistant.py              Luxile (assistente via tool calling)
│   ├── kagesekai.py              catálogo local KAGESEKAI + conversão
│   ├── embeddings.py             RAG/embeddings (bge-m3) — desligado no celular
│   ├── art.py                    imagem/vídeo via ComfyUI + DeepSeek
│   ├── tts.py                    VoxCPM2/Kokoro/XTTS/Piper/VoiceStudio
│   ├── thumbs.py                 miniaturas de assets (Pillow)
│   ├── world_pack.py             export/import de mundo (formato world pack)
│   ├── sync.py                   sync PC↔celular (sync pack, merge/branch, mídia)
│   ├── text_sanitize.py          limpeza de vazamento de prompt em fichas
│   ├── worldcheck.py             validação simbólica do plano
│   ├── metrics.py                contadores/timings em memória
│   ├── db.py                     SQLite, schema, migrações, FTS
│   ├── seeds/                    JSONs de histórias/mundos e catálogo KAGESEKAI
│   ├── data.db                   banco de produção/local; data.dev.db de dev
│   ├── art/                      imagens/vídeos/áudios gerados (estáticos)
│   ├── tts_cache/                cache de áudio (hash inclui speed)
│   ├── voices/ + kokoro/         modelos de fallback TTS
│   ├── .env                      segredos/config local (NÃO expor)
│   ├── requirements.txt          fastapi, uvicorn, httpx, requests, pillow, dotenv
│   └── test_*.py                 28 arquivos de teste unittest
├── mobile/                       Pacote Python embutido no APK
│   ├── mobile_main.py            servidor HTTP local (stdlib) + adaptador de rotas
│   └── shim/                     fastapi/, pydantic.py, art.py, tts.py, thumbs.py, dotenv.py
├── scripts/                      build/execução/testes/automação (ver seção 11)
├── evals/                        snapshots de evals de coerência/autonomia/playtest
├── dist/                         APK e build web publicados (:8000)
├── logs/                         deepseek_usage.jsonl, narration_payloads, watch_apk
├── tts_lab/                      experimentos e servidor VoxCPM2 (fora de server/)
├── start.sh                      sobe API, APK server, (Ollama se aplicável), warmup
└── .github/workflows/ci.yml      CI: testes servidor + analyze/test/build web
```

> Observação sobre o estado do repositório: há muitas modificações locais não
> commitadas (inclusive o modo celular/sincronização descrito aqui). O
> histórico git tem 5 commits até `e24c181`.

---

## 5. Backend (`server/`)

### 5.1 Fluxo de um turno de chat (`POST /api/sessions/{sid}/chat`)

1. App envia `{message, model, ooc, continue_scene, regen, request_id}`.
2. Servidor carrega sessão, NPC, protagonista, elenco (`session_cast`), mundo e
   `state` (`aux.load_state`); injeta ficha do jogador; garante estado do elenco.
   Se não houver seed, usa `resolution.seed_for_session(sid, created_at)`.
3. Idempotência: o app gera um `request_id` por envio; a chave é
   `sha1(sid:req:request_id:mensagem)` (clientes antigos sem `request_id` caem
   no hash por sessão+mensagem). Dentro de `LUMINUS_CHAT_IDEMPOTENCY_WINDOW`
   (180 s) a mesma tentativa reaproveita a resposta salva em `chat_requests`,
   mas duas ações iguais com IDs diferentes geram turnos distintos; locks em
   memória evitam duplicidade concorrente.
4. Planner (diretor de cena) em `LUMINUS_PLANNER_MODE`:
   - `always`: todo turno; `conditional` (padrão): primeiro turno/cena, cena
     encerrada, continuar/regen, mudança de lugar, a cada `PLANNER_EVERY` (4)
     turnos; `off`: nunca.
   - Usa DeepSeek (com `LUMINUS_DEEPSEEK_FORCE=1`) com timeout de 45 s;
     cooldown após timeouts seguidos.
5. Motor d20: `resolution.would_roll` decide se há teste; se sim emite
   `{"status":"rolling"}` e depois `resolution.resolve` gera um `Receipt`
   (d20 + atributo + sorte + situação, CD), aplica em `state` e envia recibo.
6. `aux.event_block` / `aux.update_state`; offscreen (`offscreen.tick`) e
   world voices (`world_voices.generate`) quando habilitados.
7. Monta prompt em duas partes para maximizar cache de prefixo DeepSeek:
   - **Prefixo estável (mensagem `system`)**: `STYLE_GUIDE` + regras extras +
     blocos fixos + ficha do NPC principal + ficha do protagonista + mundo +
     história (`_story_block`: sinopse, regras do JSON `narrative`, economia,
     capítulo atual) + capítulos anteriores + `sessions.summary`.
   - **Histórico**: mensagens com `id > summarized_until`.
   - **Cauda dinâmica (fim da última mensagem do jogador)**: estado/relação,
     cartões de memória do elenco, ambiente atual, bloco anti-repetição
     (últimas 3 respostas), busca FTS/RAG, instruções do turno (OOC, continuar
     cena, direção do planner, recibo de rolagem, eventos, ledger, threads,
     fatos por entidade, lore, knowledge block).
8. DeepSeek responde em streaming; API envia **NDJSON**: `status` (`planning`,
   `rolling`, `writing`...), `resolution`, `delta`, opcional `replace`, e por
   fim `done` com `nr`, `axes`, `vinculo`, `foco`, `commitments`, `resolution`,
   `scene`, `pacing`, `mood`, `relationship_events`, `cast`.
9. Correção de contradição: se `resolution.check_contradiction` detectar que
   a prosa contradiz o recibo, `_fix_contradiction` pede uma reescrita curta
   ao modelo; se falhar, grava `state["pending_correction"]` para o próximo
   turno (nota crítica injetada no contexto).
10. Pós-processamento: `quality` (parágrafos, lógica material, frases
    sem sentido), `guard` (anti-puppeting/anti-vazamento/repetição; pode pedir
    reescrita ao modelo utilitário), `repetition`, sanitização. Toda troca de
    texto exibido (recibo ou `quality_review`) registra antes/depois em
    `logs/replacements.jsonl` (`_log_text_replace`, `metrics.text_replacements`).
    Mensagens salvas, `sessions.turn_count` incrementado.
11. Em segundo plano: extração de fatos (`knowledge.auto_extract`), resumo
    automático (`_auto_summarize_once`/`_maybe_summarize`, quando passa de
    `LUMINUS_SUMMARIZE_AFTER` ≈ 40 mensagens; padrão 20 turnos), capítulo
    automático do servidor (`_auto_chapter`, a cada `LUMINUS_CHAPTER_EVERY`
    mensagens pendentes; condensa capítulos antigos em
    `sessions.chapters_summary`), consistência (`consistency.check`; erros
    graves recentes voltam ao prompt via `consistency.feedback_block` por
    `LUMINUS_CONSISTENCY_FEEDBACK_TURNS` turnos) e indexação RAG.
12. O pipeline do chat roda numa tarefa própria (`_produce_events` →
    `asyncio.Queue` → `StreamingResponse`): se o app desconectar no meio do
    streaming, a geração, a revisão e a gravação continuam em segundo plano.
13. App revela com máquina de escrever (`typewriter_text.dart`, ~15 cps com
    pausas em pontuação; toque completa). Com narração automática ligada, o
    app chama `/api/tts` (modo PC) ou usa `flutter_tts` (modo celular) e pausa
    a revelação até a voz começar.

### 5.2 `server/llm.py` — Narrador e rotas

- Backend padrão atual: **DeepSeek** (`deepseek://`), forçado por
  `LUMINUS_DEEPSEEK_FORCE=1`. Endpoint OpenAI-compatível:
  `LUMINUS_DEEPSEEK_URL` (padrão `https://api.deepseek.com/v1`), modelo
  `deepseek-flash` (`LUMINUS_DEEPSEEK_MODEL`/`DEEPSEEK_MODEL`).
- Pensamento desligado por padrão (`thinking: {type: disabled}` via
  `LUMINUS_DEEPSEEK_THINKING=0`).
- Orçamento opcional `LUMINUS_DEEPSEEK_BUDGET_USD`; preços por faixa de
  horário (peak UTC) aproximados; telemetria de tokens/cache/custo em memória
  e `logs/deepseek_usage.jsonl`, opcionalmente payloads em
  `logs/deepseek_narration_payloads.jsonl`.
- Fallback local (quando não forçado): Ollama principal/utilitário, llama.cpp
  via shim, ou CPU; `gpu_guard.py` escolhe tier (`full`, `two_gpu`, `one_gpu`,
  `utility`, `cpu`) conforme GPUs saudáveis e pode pedir restart de serviço
  após erro CUDA fatal.
- DeepSeek também atende chamadas auxiliares quando forçado: planner, resumo,
  escolhas, capítulos, consistência, guard, NPC forge, Luxile, direção de
  arte/vídeo e extração de fatos.
- Guardas de timeout de streaming: `LUMINUS_STREAM_FIRST_TIMEOUT`,
  `LUMINUS_STREAM_IDLE_TIMEOUT`, `LUMINUS_COMPLETE_TIMEOUT`.

### 5.3 Motor d20 (`server/resolution.py`)

- Atributos de personagens jogáveis (`kind='protagonist'`), escala **3–18**,
  padrão 10, definidos em `characters.attributes` (JSON): `corpo`, `mente`,
  `presenca`, `sorte`. `sorte` soma em todo teste.
- Perícias: `luta`, `atletismo`, `vigor`, `furtividade`, `investigacao`,
  `persuasao`; escala 0–5, padrão 0; `characters.skills` (JSON).
- Fórmulas:
  ```
  mod_atributo = floor((valor - 10) / 2)        # -4 .. +4
  mod_sorte    = floor((sorte - 10) / 4)        # -2 .. +2
  modificador  = clamp(mod_atributo + mod_sorte + situacional, -4, +6)
  ```
  Camadas nesta ordem: atributo → sorte → situação (item/ferimento/ambiente/
  perícia) → clamp. Buff/ferimento nunca altera atributo base.
- CD base por intenção: combate 13, furtividade 13, social 12, investigação 11,
  movimento 12, resistência 13. Ajustes: ferimento +1 cada (até +3), tensão
  alta +1, NR no social.
- Resultados: 20 natural = crítico; 1 natural = falha crítica; total ≥ CD+5 =
  crítico; ≥ CD = sucesso; ≥ CD−2 = parcial; senão falha.
- Ações triviais não rolam (`_should_roll`/`would_roll`).
- `Receipt` guarda intent, label, dc, modifier, roll, total, outcome, seed,
  ação, consequências, atributos/modificadores expostos (`attribute`,
  `attribute_value`, `attribute_mod`, `luck_mod`, `situational`).
- Inventário/ferimentos: listas normalizadas (`normalize_inventory`,
  `normalize_injuries`), com catálogo `ITEM_CATALOG` e efeitos declarativos;
  limites `INVENTORY_LIMIT=20`, `INJURIES_LIMIT=10`.
- **Destino (rerrolagem)**: `resolve` gera o d20 com `random.Random` a partir
  de `"{seed}:{turn}:{seq}:{intent}"`; `reroll(receipt, chapter)` gera a
  rerrolagem determinística com `"{receipt.seed}:destino:{chapter}"`
  (preserva `destiny_of` apontando para a rolagem original; modificador e CD
  não mudam). `aux.destiny_status(state, chapter)`/`use_destiny(...)`
  controlam **1 rerrolagem por capítulo**, guardando o uso e as últimas 4
  rerrolagens em `state["destiny"]["rerolls"]` (ledger); evento registrado em
  `session_events`.
- `resolution.apply` grava `state["resolution"]`, mantém `resolution_history`
  (últimas 8) e incrementa `roll_seq`; `check_contradiction` valida coerência
  entre intenção/ação.

### 5.4 Estado e ledger (`server/aux.py`)

`default_state` inclui (entre outros):

```json
{
  "turn": 0, "location": "", "time": "", "goal": "", "mood": "neutro",
  "tension": 0, "trust": 0, "passive": 0, "nr": 20,
  "axes": {"trust": 30, "intimacy": 20, "respect": 30, "tension": 20},
  "vinculo": "", "facts": [], "inventory": [], "objects": {},
  "npcs": {}, "injuries": [], "flags": {}, "npc_notes": [],
  "cast": {}, "events": [], "identity": {}, "persona": {},
  "session": {}, "moment": {}, "scene": {
    "id": 0, "title": "", "location": "", "present": [], "action": "",
    "turn": 0, "ended": false, "transition": "", "reason": ""
  },
  "relationship_events": [], "pacing": {"beat": "", "turn": 0}
}
```

Funções principais: `load_state`, `save_state`, `ensure_identity`,
`ensure_layers`/`sync_layers`/`main_layers`/`cast_layers`, `ensure_scene`,
`apply_scene`, `ensure_cast_state`, `cast_relationship`, `update_state`,
`parse_plan`/`parse_plan_json`, `ledger_block`, `knowledge_block`,
`event_block`, `relationship_block`, `npc_memory_block`, `blocks`,
`destiny_status`/`use_destiny`. Estado é salvo em `sessions.ledger` e
snapshots por mensagem em `message_states.state` (usados por branch/rewind/
ficha/recibo).

### 5.5 Narração: prompts, qualidade, guarda e memória

- `prompts.py`: `STYLE_GUIDE`, `NPC_SYSTEM_TEMPLATE`, `PROTAGONIST_TEMPLATE`,
  `CHARACTER_CREATION_SYSTEM`, `REFINE_SYSTEM`, `OPENING_SYSTEM`,
  `TITLE_SYSTEM`, `SUMMARY_SYSTEM`, `OOC_NOTE`, `CONTINUE_NOTE`,
  `CAST_TEMPLATE`, `STATE_LAYERS_TEMPLATE`, `MEMORY_CARD_TEMPLATE`,
  `CHARACTER_SCHEMA`, `IDENTITY_SYSTEM`, `ART_DIRECTOR_SYSTEM`,
  `FREE_IMAGE_SYSTEM` (+ photoreal/adult), `SCENE_DIRECTOR_SYSTEM`,
  `VIDEO_DIRECTOR_SYSTEM`, `KEYFRAME_DIRECTOR_SYSTEM`, `CHOICES_SYSTEM`,
  `CHOICES_SCHEMA`, `PLANNER_SYSTEM`, `PLANNER_SCHEMA`, `CHAPTER_SYSTEM`,
  `RECAP_SYSTEM`; builders `npc_card`, `cast_card`, `protagonist_card`,
  `world_card`, `place_block`, `build_system`, `dynamic_context`,
  `creation_prompt`. Guia completo em `PROMPT_DO_JOGO.md`.
- `quality.py`: pós-processamento local (sem modelo): `format_narration`,
  `apply_known_fixes`, `strip_meta_voice`, `detect_logic_issues`,
  `drop_logic_sentences`, `trim_to_words`, fingerprints/duplicidade.
- `guard.py`: detecta/redige/reescreve problemas pós-geração
  (anti-puppeting, anti-vazamento de segredo, repetição); `needs_rewrite`,
  `rewrite_prompt`, `redact`, `scrub`, `clean`.
- `repetition.py`: extrai frases/imagens repetidas das últimas respostas e
  monta bloco anti-repetição.
- `knowledge.py`: extrai fatos JSON por turno (`parse_facts`, `save_facts`,
  `auto_extract`) para `entity_facts` com visibilidade `known_by`.
- `commitments.py`: threads/compromissos (`threads`), validação de plano,
  auditoria de narração, `commitment_checks`, estatísticas de sobrevivência.
- `consistency.py`: checagem por LLM (`check`, `save`, `recent`) em
  `consistency_checks`.
- `offscreen.py`: simula vida de NPCs fora de cena (`tick`, `block`) a cada
  `LUMINUS_OFFSCREEN_EVERY` turnos; gera eventos/rumores.
- `world_voices.py`: cartas, avisos, boatos e relatórios com autores,
  `truth_status`, `known_by`, `claims`; persistidos em `world_voices`.
- `story_scenes.py`: cenas especiais de vínculo por capítulo (`SCENES`,
  `CENA_POR_CAPITULO`), com confiança, apagamento, níveis e resolução
  determinística.
- `npc_forge.py`: criação profunda de NPC em três estágios (Pensador → Juiz →
  Síntese), com schemas próprios e roteamento de modelo/pool.
- `assistant.py` (Luxile): assistente criativo via tool calling DeepSeek;
  lê personagens/histórias/mundos/sessões, propõe alterações em cartões
  (`/api/assistant/apply`) e converte personagens KAGESEKAI em NPC narrativo
  ou protagonista. Chats salvos em tabelas próprias (`assistant_*`, criadas
  em runtime via `_ensure_tables`).
- `kagesekai.py`: catálogo local `server/seeds/kagesekai/characters.json`,
  limpeza de HTML, extração de seções, conversão para ficha Luminus.
- `text_sanitize.py`: limpa vazamento de instruções de prompt em fichas.
- `worldcheck.py`: validação simbólica do plano (IVIE/MOSAIC).
- `embeddings.py`: RAG por embeddings (`bge-m3`) via servidor utilitário;
  desligado no modo celular (`LUMINUS_RAG=0`) e sem GPU utilitária.

### 5.6 Arte, vídeo e voz (modo PC)

- `art.py`: provedor `comfyui` com pool de workers (`LUMINUS_COMFY_POOL`),
  retries/cooldown/fallback; modelos Flux (pintura), Animagine XL 4.0 (anime),
  Lustify SDXL (fotorreal adulto); identidade visual estável por seed/nome
  (`ensure_identity`, `visual_prompt`, `art_seed`, `visual_style`, `portraits`);
  capa de personagem/história, retratos/expressões, cena
  (`/api/sessions/{sid}/scene`), imagem livre (`/api/art/free`), galeria.
- Vídeo: LTX-Video 2B distilled fp8 em modo cinematográfico padrão
  (`LUMINUS_VIDEO_MODE=cinematic`): keyframe Animagine 1216×704 → I2V
  strength ~0.95, 1024×576, 24 fps, 10 steps, CRF 20, 5 s.
- `tts.py`: voz padrão `voxcpm/makima` (`LUMINUS_TTS_VOICE`) via serviço `:3905` (`/health`,
  `/voices`, `/tts`), timeout até 5–10 min; divide texto em blocos de 220
  caracteres com pausa 0,12 s; `optimize=False`; cache em `server/tts_cache/`
  com hash incluindo `speed`. Fallbacks explícitos: Kokoro (`pf_dora` etc.),
  XTTS, Piper (`voices/pt_BR-*`), VoiceStudio (`:3900`). Erros do Vox não caem
  silenciosamente em outro backend.
- `tts_lab/vox_server.py`: servidor HTTP do VoxCPM2 (GPU 1), perfis de
  voz em `tts_lab/vox_voices.json` (default, makima clonada etc.);
  `vox_pool_manager.py` gerencia workers adicionais.

---

## 6. Banco de dados (`server/db.py`, SQLite `server/data.db`)

22 tabelas (`db.SCHEMA`):

| Tabela | Papel |
|---|---|
| `worlds` | mundos (nome, descrição) |
| `places` | lugares do mundo (atmosfera, regras, tags) |
| `world_facts` | lore/fatos canônicos do mundo |
| `characters` | NPCs e protagonistas (ficha longa, voz, retratos, visual, `attributes`, `skills`, `kagesekai_id`, `archived`, `sync_id`) |
| `stories` | histórias (sinopse, `narrative` JSON com regras/arcos/lore/economia/capítulos, capa, elenco, `visibility`, `review_state`, `plays`, `likes`, `sync_id`) |
| `sessions` | sessão de jogo: personagem, protagonista, história, título, `summary`, `summarized_until`, `chapters_summary`, `turn_count`, `ledger` JSON, `recap`, cena (imagem/prompt/vídeo), `parent_id`/`branch_from`, `archived`, `place_id`, `story_id`, `sync_id` |
| `messages` | histórico do chat (`role`, `content`, timestamps, `sync_id`) |
| `message_states` | snapshot do estado por mensagem + `resolution` (recibo) |
| `message_vectors` | vetores de embedding por mensagem (RAG) |
| `message_fts` (+ `fts_meta`) | índice FTS5 de mensagens (triggers automáticos) |
| `chat_requests` | idempotência de respostas do chat por `request_key` |
| `session_cast` | elenco secundário presente na sessão |
| `chapters` | capítulos/resumos por faixa de mensagens |
| `threads` | fios/compromissos narrativos (status, setup, payoff, prazo, entidades) |
| `entity_facts` | memória em grafo por sessão/entidade/fato/known_by |
| `commitment_checks` | auditoria de compromissos por turno |
| `world_voices` | cartas/rumores/relatórios (mundo ou sessão) |
| `session_events` | telemetria por turno: tempos, tokens, cache, custo, eventos |
| `consistency_checks` | resultados de checagens de coerência |
| `mana` | linha única de saldo diário (legado/UI) |
| `assets` | galeria de imagens/vídeos gerados (path, prompt, seed, custo, vínculos) |
| `personas` | personas/aparências para histórias |

Migrações são feitas com `db._ensure_column` em `db.init()` (idempotente),
incluindo `sync_id` em `worlds, places, characters, stories, sessions,
messages`. `db.connect()` usa WAL e `foreign_keys=ON`. `db.search_messages`
faz busca FTS por termos PT-BR com stopwords.

Bancos: `server/data.db` (produção/local) e `server/data.dev.db` (dev, gerado
por `scripts/seed_dev.py`); backups `data.db.bak-*`.

---

## 7. API HTTP (`server/main.py`)

Autenticação: com `LUMINUS_REQUIRE_ADMIN_KEY=1`, toda rota mutante
(`POST/PUT/PATCH/DELETE`) exige header `x-admin-key` igual a
`LUMINUS_ADMIN_KEY` (sem chave/inválida → HTTP 403). Com
`LUMINUS_REQUIRE_ADMIN_READS=1` as leituras (`GET/HEAD`) também exigem a
chave, exceto `/api/ping`, `/api/auth/status`, `/` e `/art/...`. O app envia a
chave salva em Ajustes → Administração em todas as chamadas de API. CORS:
`LUMINUS_CORS_ORIGINS` (lista separada por vírgula) ou, por padrão, só
origens de localhost/rede privada (sem `*`).

Rotas (126 no total, agrupadas):

- **Diagnóstico/controle**: `GET /`, `/favicon.ico`, `/api/ping`, `/api/warmup`
  (GET/POST), `/api/health`, `/api/gpu` (GET), `/api/gpu/check`,
  `/api/gpu/reset`, `/api/deepseek` (GET/POST), `/api/auth/status`,
  `/api/providers`, `/api/providers/test`, `/api/models`, `/api/metrics`,
  `/api/costs`.
- **Voz**: `GET /api/voices`, `POST /api/tts`.
- **Arte/galeria**: `POST /api/art/cover`, `/api/art/free`,
  `GET /api/art/gallery`, `DELETE /api/art/{name}`,
  `POST /api/characters/{cid}/portraits|visual|avatar`,
  `POST /api/sessions/{sid}/scene|video`,
  `POST /api/stories/{story_id}/cover|scene-image`.
- **Mundos/lugares/fatos**: `/api/worlds` (GET/POST/PUT),
  `/api/worlds/{wid}/export`, `/api/worlds/import`, `/api/worlds/{wid}/facts`
  (GET/POST), `/api/facts/{fid}` (DELETE), `/api/places` (GET/POST/PUT/DELETE).
- **Mana**: `GET /api/mana`, `POST /api/mana/daily|spend`.
- **Personagens**: `/api/characters` (GET/POST), `/api/characters/{cid}`
  (GET/PUT/DELETE), `POST .../archive`, `/api/assist/character`,
  `/api/assist/refine`, perguntas/respostas do Luxile em `/api/assistant/chat`,
  `/api/assistant/apply`, `/api/assistant/chats` (GET/GET/DELETE).
- **Sessões**: `/api/sessions` (GET/POST), `/api/sessions/{sid}` (GET/DELETE),
  `POST .../opening`, `.../archive`, `.../reset`, `.../chat` (streaming NDJSON),
  `GET .../messages`, `/search`, `/chronicle`, `GET/POST .../voices`,
  `POST .../reindex|consistency`, `.../summarize`, `GET .../memory`,
  `/stats`, `/scene`, `/sheet`, `/threads`, `/codex`, `/report`, `/director`,
  `/digest`, `/commitments`, `/relationship`, `/relationship/events`,
  `GET/POST/DELETE .../cast`, `/recap`, `/chapter_status`, `/chapters`
  (GET/POST), `/choices`, `/tree`, `/branch`, `/rewind`, `/destiny`,
  `/story` (GET/PATCH), `/story/scene` (GET/POST prepare/resolve),
  `PUT/DELETE .../messages/{mid}`, `POST .../messages/{mid}/truncate`.
- **Histórias/assets/personas**: `/api/stories` (GET/POST), `/api/stories/{id}`
  (GET/PUT/DELETE), `POST /api/stories/{story_id}/start`, `.../publish`;
  `/api/assets` (GET/POST), `PATCH/DELETE /api/assets/{id}`;
  `/api/personas` (GET/POST/PUT/DELETE).
- **Sincronização PC↔celular**: `GET /api/sync/status`,
  `GET /api/sync/export`, `POST /api/sync/import`, `POST /api/sync/push`.

## 8. App Flutter (`app/`)

- `main.dart`: carrega `admin_key`; tenta PC (`server_url` + `discover()` UDP +
  `serverReachable`); se PC online usa modo PC e, em Android com
  `mobile_ever_used`, sobe o Python local em background e envia pendências;
  se PC offline em Android/iOS chama `MobileMode.start` (fallback) e marca
  `mobile_ever_used`.
- `api.dart`: modelos (`World`, `Story`, `Asset`, `Persona`, `Place`,
  `WorldVoice`, `Character`, `Session`, `SessionCast`, `Choice`, `ChatChunk`,
  `ManaInfo`, etc.) e `ApiClient` estático com todas as chamadas (`_u(path)`
  relativo a `baseUrl`), `chatStream` (NDJSON), `discover`, `serverReachable`,
  `syncPullFromPc`/`syncPushToPc` (sempre via `127.0.0.1:5111` local),
  `mediaUrl(path)`.
- `mobile_mode*.dart`: `MobileMode` (`enabled`, `ready`, `error`, `localUrl`,
  `supported`); `mobile_mode_io.dart` chama
  `SeriousPython.run(appFileName: 'mobile_main.py', environmentVariables: {...})`
  com `DEEPSEEK_API_KEY`, `LUMINUS_DEEPSEEK_MODEL`, `LUMINUS_DEEPSEEK_FORCE=1`,
  `LUMINUS_DEEPSEEK_THINKING=0`, `LUMINUS_REQUIRE_ADMIN_KEY=0`, `LUMINUS_RAG=0`,
  `LUMINUS_API_PORT=5111`, e faz polling de `/api/health` até 60 s.
- Telas:
  - `splash_screen.dart` — splash animado estilo KAGESEKAI (~2,4 s).
  - `bootstrap_screen.dart` — health do servidor, warmup (modo PC), update de
    APK; em fallback mostra erro orientando chave/servidor local.
  - `home_shell.dart` — navegação inferior; em modo celular oculta Estúdio e
    Luxile; timer de 30 s tenta sincronizar com o PC automaticamente.
  - `home_screen.dart` — início/retomada.
  - `stories_screen.dart`, `story_detail_screen.dart` — catálogo, capa,
    elenco, início de história, publicação.
  - `sessions_screen.dart` — lista de sessões/campanhas.
  - `characters_screen.dart`, `character_form_screen.dart` — fichas,
    protagonistas (atributos/perícias em etapas), retratos/expressões.
  - `chat_screen.dart` (~7 mil linhas) — visual novel: modos cena/leitura/mesa,
    retrato de quem fala, máquina de escrever, dado (overlay), escolhas,
    imagem/vídeo de cena, resumo, capítulos, recibo, ficha, fios/códice,
    Destino, narração automática (`audioplayers` + `/api/tts` no PC;
    `flutter_tts` no celular), painel de desempenho do turno.
  - `cast_screen.dart` — elenco da sessão e relações.
  - `places_screen.dart` — lugares do mundo.
  - `image_studio_screen.dart` — geração livre de imagens (oculto no celular).
  - `gallery_screen.dart` — galeria de assets.
  - `assistant_screen.dart` — Luxile (oculto no celular).
  - `settings_screen.dart` — leitura, modo celular (chave/modelo DeepSeek,
    status do fallback), conexão com PC, sincronizar com PC, export/import
    world packs, desempenho/custo, administração, update, sobre.
- Widgets: `dice_roll.dart`, `fx.dart` (brasa/fundo), `game_icon.dart`,
  `ornate_frame.dart`, `scene_video_dialog.dart`, `session_report.dart`,
  `typewriter_text.dart`.
- Testes Flutter em `app/test/` (destiny, choice, world_voice,
  session_report, story_text, character_form, api_media, widget) — 14 testes.

---

## 9. Modo celular e sincronização

### 9.1 Como o fallback funciona

1. Boot tenta o PC primeiro (`server_url` salvo, UDP `:5112`, fallbacks
   `LUMINUS_SERVER`/Tailscale). `serverReachable` faz `GET /api/ping`.
2. Se PC responde: modo PC normal (recursos completos).
3. Se PC não responde e a plataforma suporta (Android/iOS via APK):
   - `MobileMode.enabled = true`; `ApiClient.baseUrl = http://127.0.0.1:5111`.
   - `SeriousPython.run("mobile_main.py")` inicia um CPython 3.13 embutido no
     diretório de dados do app (cwd gravável), com `data.db` e `art/` locais.
   - `mobile_main.py` define defaults (DeepSeek forçado, sem admin key, RAG off,
     planner `conditional`, summarize auto), importa o `main.py` real com
     shims (`mobile/shim`) e sobe um `ThreadingHTTPServer` da stdlib em
     `127.0.0.1:5111`, roteando via `app.dispatch(request)`.
   - O app continua usando `ApiClient` sem alterações de tela; o protocolo é o
     mesmo (JSON e NDJSON).
4. Quando em modo celular o timer do `HomeShell` (30 s, cooldown 60 s) detecta
   o PC alcançável e chama `POST /api/sync/push_to_pc` no servidor local, que
   exporta o banco local e envia ao PC. Em modo PC, se `mobile_ever_used` está
   marcado, o app sobe o Python local em background na abertura e empurra
   pendências.

### 9.2 O que fica desabilitado no modo celular

- Rotas interceptadas com **503** em `mobile_main.py`: `/api/tts`,
  `/api/art*`, `/api/assets*`, `/api/sessions/{sid}/scene|video`,
  `/api/characters/{cid}/portraits|visual|avatar`,
  `/api/stories/{sid}/cover|scene-image`, `/api/assist*`, `/api/assistant*`
  (Luxile), `/api/warmup`, `/api/gpu*`.
- `/api/voices` responde lista vazia com default `android`; a narração usa
  `flutter_tts` (`pt-BR`, rate 0.45).
- `/api/health` é respondido pelo adaptador móvel com `"mobile": true`,
  `"capabilities": {mobile, art:false, video:false, tts:false,
  native_tts:true, assistant:false, images:true}`, `deepseek` status,
  `metrics`, `planner`, `summarize`.
- Na UI: abas Estúdio e Luxile somem; geração de imagem/vídeo mostra aviso de
  que fica no PC.
- Logos/estilos de imagem locais são servidos em `GET /art/<arquivo>` a partir
  do `ART_DIR` do celular (com proteção de path traversal).

### 9.3 Pacote móvel (`mobile/` + `scripts/stage_mobile_py.sh`)

- `scripts/stage_mobile_py.sh <destino>` copia `mobile/mobile_main.py`,
  `mobile/shim/`, os módulos puros de `server/` (lista `SERVER_MODULES`,
  incluindo `main.py`, `sync.py`) e `server/seeds/` (exclui `art.py`, `tts.py`,
  `thumbs.py` reais — os shims substituem).
- Shims:
  - `shim/fastapi/`: `FastAPI` (registro de rotas via decorators, match de
    path params, query params, `Header`, middleware http, `Request`,
    `HTTPException`, `StaticFiles`, `CORSMiddleware`), `responses` (`Response`,
    `JSONResponse`, `HTMLResponse`, `PlainTextResponse`, `StreamingResponse`).
  - `shim/pydantic.py`: `BaseModel` com coerção simples de anotações
    (inclusive unions, listas, dicts), defaults copiados, `model_dump()`.
  - `shim/art.py`, `shim/tts.py`, `shim/thumbs.py`: stubs com `__getattr__`
    que lança erro/retorna vazio; `art.status()` informa desligado;
    `art.gallery(limit)` lista arquivos locais.
  - `shim/dotenv.py`: no-op.
- Dependência Python instalada no pacote: apenas **httpx** (puro Python) via
  `dart run serious_python:main package ... -p Android -r httpx --cleanup`.
- `scripts/build_apk.sh`: exporta `SERIOUS_PYTHON_VERSION=3.13` (default),
  `SERIOUS_PYTHON_APP`, `SERIOUS_PYTHON_SITE_PACKAGES`, chama
  `stage_mobile_py.sh`, empacota e roda `flutter build apk --release`.
- `minSdk` no Gradle: `maxOf(flutter.minSdkVersion, 23)`.
- O APK leva `assets/app.zip`, `assets/sitepackages.zip`, `assets/stdlib.zip`,
  `libpython3.13.so` e `libdart_bridge.so` por ABI.

### 9.4 Sincronização (`server/sync.py`)

Formato **`luminus-sync-pack` v1** (`SYNC_FORMAT`/`SYNC_VERSION`):

```text
{
  format, version, exported_at,
  worlds: [{sync_id, name, description, created_at}],
  places: [{sync_id, world_sync_id, ...}],
  world_facts: [{world_sync_id, text, keys, created_at}],
  characters: [campos de characters sem id/world_id + sync_id + world_sync_id],
  stories: [campos de stories sem ids + cast_sync_ids/cast_map_sync/
            default_character_sync_id + world_sync_id],
  sessions: [{
    session: {campos sem ids + sync_id + character_sync_id +
              protagonist_sync_id + place_sync_id + story_sync_id +
              parent_sync_id + branch_from_sync_id},
    messages: [{sync_id, role, content, created_at}],
    message_states: [{message_sync_id, state, created_at}],
    cast: [{character_sync_id, position, created_at}],
    chapters: [{number, summary, start_sync_id, end_sync_id, created_at}],
    threads: [...],
    entity_facts: [...],
    voices: [...]
  }],
  world_voices: [...],
  media: ["/art/..."],
  counts: {worlds, characters, stories, sessions, messages, media}
}
```

- `ensure_schema`: adiciona `sync_id` (UUID) e índices nas tabelas
  sincronizadas; `_ensure_ids` gera IDs estáveis na exportação.
- Exportação (`export_pack(conn, art_dir)`): exporta o banco inteiro com
  remapeamento de FKs para `*_sync_id`; coleta caminhos `/art/...` referenciados
  no JSON exportado que existem em `art_dir` (retratos/sprites/capas/cenas).
- Importação (`import_pack(conn, pack, origin, on_conflict)`):
  - Mundos/lugares/fatos/personagens/histórias: cria pelo `sync_id` se não
    existir; se já existir, mantém o registro local (não sobrescreve edições).
    Facts evitam duplicidade por `(world_id, texto)`; vozes de mundo por
    `(world_id, title, body, source)`.
  - **Sessões**:
    - Não existe `sync_id` → insere sessão + mensagens + filhos (`_insert_bundle`,
      `_replace_children`).
    - Existe e o celular não tem nada novo (`common == len(incoming)`): no
      máximo atualiza metadados se `updated_at` for mais novo e mesmo tamanho.
    - PC é prefixo do pacote (`common == len(local)`): **fast-forward** — anexa
      mensagens novas, atualiza metadados e substitui filhos.
    - Divergência (ambos avançaram ou histórico diferente):
      - no PC (`on_conflict="branch"`): cria uma **nova sessão ramificada**
        (`parent_id` = sessão local, `branch_from` = última mensagem comum,
        título `"<título> (ramificacao do celular)"`), com novo `sync_id`, e
        devolve `rekey: {sync_id_antigo: sync_id_novo}`.
      - no celular (`on_conflict="skip"`, usado no pull): apenas registra em
        `conflicts_skipped`.
- Endpoints:
  - No PC: `GET /api/sync/export`, `POST /api/sync/push` (recebe do celular,
    `origin="phone"`, `on_conflict="branch"`), `POST /api/sync/import`,
    `GET /api/sync/status`.
  - No servidor local do celular (`mobile_main.py`):
    - `POST /api/sync/pull` `{pc_url, admin_key}` → baixa export do PC, importa
      com `on_conflict="skip"`, baixa imagens faltantes para `ART_DIR`.
    - `POST /api/sync/push_to_pc` `{pc_url, admin_key}` → exporta banco local,
      envia ao PC, aplica `rekey` (atualiza `sessions.sync_id` locais).
    - `GET /api/sync/status` → contagens.
- Download de mídia: `urllib` por `/art/<nome>` para cada item de `media`,
  ignorando existentes; proteção contra path traversal.

### 9.5 Limitações conhecidas do modo celular/sync

- O fallback é decidido no boot: se o PC cair no meio de uma sessão em modo PC,
  não há troca automática de servidor no meio do turno (é preciso reabrir o app
  para o boot detectar e cair no local).
- Sincronização de entidades é **create-only** (não propaga edições/remoções
  de mundos, personagens, histórias ou lugares já existentes; apenas sessões
  fazem fast-forward/branch).
- Imagens só descem PC → celular para arquivos referenciados nos dados; imagens
  soltas da galeria (`assets`) não são sincronizadas e o celular não envia
  imagens novas ao PC.
- `DeepSeek` key fica em `SharedPreferences` (não em armazenamento seguro).
- O modo celular não foi executado ainda em aparelho físico neste ambiente
  (não havia dispositivo ADB conectado); o APK compilou e o pacote Python foi
  validado localmente com DeepSeek simulado.
- `Luxile`, arte/vídeo e VoxCPM ficam indisponíveis no celular; a voz depende
  do TTS do Android (qualidade/vozes variam por aparelho).

---

## 10. Configuração, serviços e GPUs

### 10.1 Variáveis de ambiente (nomes; valores em `server/.env`)

Lista completa dos nomes presentes em `server/.env` (mais variáveis opcionais
lidas pelo código/modo celular). Nenhum valor é reproduzido aqui.

- **DeepSeek**: `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`,
  `LUMINUS_DEEPSEEK_MODEL`, `LUMINUS_DEEPSEEK_URL` (opcional),
  `LUMINUS_DEEPSEEK_FORCE`, `LUMINUS_DEEPSEEK_THINKING`,
  `LUMINUS_DEEPSEEK_BUDGET_USD`, `LUMINUS_DEEPSEEK_FALLBACK`,
  `LUMINUS_NARRATION_PAYLOAD_LOG`, `LUMINUS_STREAM_FIRST_TIMEOUT`,
  `LUMINUS_STREAM_IDLE_TIMEOUT`, `LUMINUS_COMPLETE_TIMEOUT`.
- **Motor/prompt/narração**: `LUMINUS_MODEL`, `LUMINUS_MODEL_FULL`,
  `LUMINUS_MODEL_1GPU`, `LUMINUS_MODEL_2GPU`, `LUMINUS_MODEL_CPU`,
  `LUMINUS_MODEL_UTILITY`, `LUMINUS_UTILITY_MODEL`, `LUMINUS_UTILITY_URL`,
  `OLLAMA_URL`, `LUMINUS_CTX_1GPU`, `LUMINUS_CTX_2GPU`, `LUMINUS_CTX_CPU`,
  `LUMINUS_CTX_UTILITY`, `LUMINUS_MAX_WORDS`, `LUMINUS_NARRATION_TOKENS`,
  `LUMINUS_NARRATION_MAIN_TOKENS`, `LUMINUS_NARRATION_CONTINUATIONS`,
  `LUMINUS_PROMPT_BUDGET_CHARS`, `LUMINUS_EXTRA_BUDGET_CHARS`,
  `LUMINUS_HISTORY_CAP`, `LUMINUS_MEMORY_BUDGET`,
  `LUMINUS_MEMORY_CARDS_BUDGET`, `LUMINUS_MEMORY_SEARCH`,
  `LUMINUS_MEMORY_HITS`, `LUMINUS_SUMMARY_BUDGET_CHARS`,
  `LUMINUS_CHAPTER_BUDGET_CHARS`, `LUMINUS_LORE_BUDGET_CHARS`,
  `LUMINUS_PLANNER`, `LUMINUS_PLANNER_MODE`, `LUMINUS_PLANNER_EVERY`,
  `LUMINUS_PLANNER_TIMEOUT`, `LUMINUS_PLANNER_MODEL`,
  `LUMINUS_PLANNER_COOLDOWN`, `LUMINUS_CHAT_IDEMPOTENCY_WINDOW`,
  `LUMINUS_RESOLUTION`, `LUMINUS_QUALITY_MODE`, `LUMINUS_LOGIC_REVIEW`,
  `LUMINUS_LOGIC_REVIEW_TIMEOUT`, `LUMINUS_GUARD`, `LUMINUS_GUARD_REWRITE`,
  `LUMINUS_GUARD_REWRITE_TIMEOUT`, `LUMINUS_GUARD_MODEL`,
  `LUMINUS_OFFSCREEN`, `LUMINUS_OFFSCREEN_EVERY`, `LUMINUS_VOICES`,
  `LUMINUS_VOICES_EVERY`, `LUMINUS_SUMMARIZE_AUTO`,
  `LUMINUS_SUMMARIZE_AFTER`, `LUMINUS_SUMMARIZE_CHUNK`,
  `LUMINUS_CHAPTER_EVERY`, `LUMINUS_CHAPTER_MODEL`,
  `LUMINUS_CONSISTENCY_AUTO`, `LUMINUS_RAG`, `LUMINUS_EMBED_*`.
- **GPUs/vigia/fallback**: `LUMINUS_EXPECTED_MAIN_GPUS`,
  `LUMINUS_EXPECTED_UTILITY_GPUS`, `LUMINUS_PRIMARY_MIN_GPUS`,
  `LUMINUS_GPU_MAIN_MATCH`, `LUMINUS_GPU_UTILITY_MATCH`,
  `LUMINUS_GPU_POLL_SECONDS`, `LUMINUS_GPU_FAILURE_THRESHOLD`,
  `LUMINUS_GPU_RECOVERY_THRESHOLD`, `LUMINUS_GPU_FAILURE_COOLDOWN`,
  `LUMINUS_GPU_RESTART_DIR`, `LUMINUS_SKIP_PRIMARY`, `LUMINUS_KEEP_ALIVE`,
  `LUMINUS_FALLBACK_MODEL`, `LUMINUS_FALLBACK_URL`.
- **NPC/Luxile/KAGESEKAI**: `LUMINUS_NPC_DEEP`, `LUMINUS_NPC_JUDGE`,
  `LUMINUS_NPC_POOL_URL`, `LUMINUS_NPC_POOL_KEY`, `LUMINUS_NPC_POOL_MODEL`,
  `LUMINUS_NPC_POOL_TASK`, `LUMINUS_NPC_POOL_TIMEOUT`,
  `LUMINUS_NPC_POOL_ATTEMPTS`, `LUMINUS_NPC_USE_DEEPSEEK`,
  `LUMINUS_NPC_DEEPSEEK_MODEL`, `LUMINUS_NPC_ALLOW_CPU`,
  `LUMINUS_NPC_ALLOW_MAIN`, `LUMINUS_NPC_STAGE_TIMEOUT`,
  `LUMINUS_NPC_SYNTH_ROUTE`, `LUMINUS_NPC_THINKER_CANDIDATES`,
  `LUMINUS_NPC_THINKER_GRACE`.
- **Arte (geral/ComfyUI/checkpoints)**: `POLLINATIONS_TOKEN`,
  `LUMINUS_ART_PROVIDER`, `LUMINUS_ART_URL`, `LUMINUS_ART_DIR`,
  `LUMINUS_ART_WIDTH`, `LUMINUS_ART_HEIGHT`, `LUMINUS_ART_MODEL`,
  `LUMINUS_ART_COOLDOWN`, `LUMINUS_COMFY_URL`, `LUMINUS_COMFY_SERVICE`,
  `LUMINUS_COMFY_GPU`, `LUMINUS_COMFY_POOL`, `LUMINUS_COMFY_UNET`,
  `LUMINUS_COMFY_AUTOSTART`, `LUMINUS_COMFY_FREE_AFTER`,
  `LUMINUS_COMFY_ATTEMPTS`, `LUMINUS_COMFY_WAIT`,
  `LUMINUS_SCENE_WIDTH`, `LUMINUS_SCENE_HEIGHT`,
  `LUMINUS_ADULT_CFG`, `LUMINUS_ADULT_CHECKPOINT`,
  `LUMINUS_ADULT_NEGATIVE`, `LUMINUS_ADULT_PREFIX`,
  `LUMINUS_ADULT_SAMPLER`, `LUMINUS_ADULT_SCHEDULER`,
  `LUMINUS_ADULT_STEPS`, `LUMINUS_ADULT_VPRED`,
  `LUMINUS_PHOTOREAL_CFG`, `LUMINUS_PHOTOREAL_CHECKPOINT`,
  `LUMINUS_PHOTOREAL_NEGATIVE`, `LUMINUS_PHOTOREAL_PREFIX`,
  `LUMINUS_PHOTOREAL_SAMPLER`, `LUMINUS_PHOTOREAL_SCHEDULER`,
  `LUMINUS_PHOTOREAL_STEPS`, `LUMINUS_PHOTOREAL_STYLE`,
  `LUMINUS_VIDEO_CFG`, `LUMINUS_VIDEO_CHECKPOINT`, `LUMINUS_VIDEO_CLIP`,
  `LUMINUS_VIDEO_CLIP_NODE`, `LUMINUS_VIDEO_CRF`, `LUMINUS_VIDEO_FPS`,
  `LUMINUS_VIDEO_HEIGHT`, `LUMINUS_VIDEO_WIDTH`,
  `LUMINUS_VIDEO_I2V_STRENGTH`, `LUMINUS_VIDEO_KEYFRAME_HEIGHT`,
  `LUMINUS_VIDEO_KEYFRAME_WIDTH`, `LUMINUS_VIDEO_KEYFRAME_SUFFIX`,
  `LUMINUS_VIDEO_MODE`, `LUMINUS_VIDEO_SECONDS`, `LUMINUS_VIDEO_STEPS`,
  `LUMINUS_VIDEO_TIMEOUT`, `LUMINUS_UNLOAD_TTS_FOR_ART`.
- **Voz**: `LUMINUS_TTS_VOICE`, `LUMINUS_VOXCPM_URL`,
  `LUMINUS_VOXCPM_SPEED`, `LUMINUS_VOXCPM_TIMEOUT`, `LUMINUS_VOX_POOL_FILE`,
  `LUMINUS_XTTS_*`, `LUMINUS_KOKORO_SPEED`, `LUMINUS_PIPER_LENGTH`,
  `LUMINUS_VOICESTUDIO_*` (e, no `tts_lab`, `LUMINUS_VOXCPM_HOST`,
  `LUMINUS_VOXCPM_PORT`, `LUMINUS_VOXCPM_MODEL`, `LUMINUS_VOXCPM_MAX_CHARS`,
  `LUMINUS_VOXCPM_CFG`, `LUMINUS_VOXCPM_STEPS`, `LUMINUS_VOXCPM_CHUNK_CHARS`,
  `LUMINUS_VOXCPM_OPTIMIZE`, `LUMINUS_VOXCPM_VOICES_FILE`).
- **Admin/rede/outros**: `LUMINUS_ADMIN_KEY`, `LUMINUS_REQUIRE_ADMIN_KEY`,
  `LUMINUS_REQUIRE_ADMIN_READS`, `LUMINUS_CORS_ORIGINS`,
  `LUMINUS_REPLACE_LOG`, `LUMINUS_CONSISTENCY_AUTO`,
  `LUMINUS_CONSISTENCY_MODEL`, `LUMINUS_CONSISTENCY_FEEDBACK_TURNS`,
  `LUMINUS_PENDING_CORRECTION_TURNS`, `LUMINUS_API_PORT`,
  `LUMINUS_DISCOVERY_PORT`, `LUMINUS_HOST`, `LUMINUS_DB`, `LUMINUS_MOBILE`,
  `LUMINUS_MOBILE_HOST`.

> `server/requirements.txt`: `fastapi==0.143.3`, `uvicorn[standard]==0.54.0`,
> `httpx==0.28.1`, `requests==2.34.2`, `pillow==13.0.0`,
> `python-dotenv==1.2.4` (mais numpy/etc. no ambiente venv para TTS).

### 10.2 GPUs e serviços

| GPU | PCI | Placa | Uso principal | Serviço |
|---|---|---|---|---|
| 0 | `01:00` | RTX 3060 Ti 8 GB | ComfyUI `:8189`; fallback Vox | `luminus-comfy-gpu0.service` |
| 1 | `02:00` | RTX 3060 Ti 8 GB | VoxCPM2 `:3905` | `luminus-voxcpm.service` |
| 2 | `05:00` | RTX 3060 Ti 8 GB | ComfyUI `:8188` | `luminus-comfy.service` |
| 3 | `09:00` | RTX 2060 12 GB | ComfyUI `:8191`; fallback XTTS | `luminus-comfy-gpu3.service` |

Serviços systemd de usuário: `luminus-api`, `luminus-voxcpm`,
`luminus-comfy-gpu0`, `luminus-comfy`, `luminus-comfy-gpu3`, `luminus-apk`
(`:8000` servindo `dist/`), `luminus-build` (watcher do APK),
`luminus-gpu-stability`, `luminus-llamacpp*` (opcionais). Instabilidade
conhecida: quedas `Xid 79`/`Xid 154` diagnosticadas como causa física de
alimentação/cabos/riser, não software.

---

## 11. Execução, build, testes e scripts

### 11.1 Subir o sistema

```bash
./start.sh
# Sobe Ollama (se não estiver em modo DeepSeek), API :5111, servidor de APK :8000,
# e dispara warmup. Com LUMINUS_DEEPSEEK_FORCE=1 no .env, ignora Ollama local.

systemctl --user start luminus-api luminus-voxcpm \
  luminus-comfy-gpu0 luminus-comfy luminus-comfy-gpu3
```

### 11.2 Build e testes

```bash
./scripts/tests.sh                 # unittest servidor (gate) + flutter analyze/test
./scripts/build_apk.sh             # stage mobile py + serious_python package + APK release + publica dist/
./scripts/build_web.sh             # build web em dist/web
./scripts/stage_mobile_py.sh DIR   # monta pacote Python móvel (usado no build APK)
./scripts/watch_apk.py             # watcher de rebuild do APK
```

- Testes servidor: `cd server && .venv/bin/python -m unittest <módulo>` (ou os
  módulos listados em `scripts/tests.sh` / CI; a suíte completa via
  `python -m unittest discover -s . -p "test_*.py"` tem 30 arquivos
  `test_*.py`, incluindo `test_sync`, `test_chapters`,
  `test_consistency_feedback`, `test_story_scenes`, `test_llm_deepseek`,
  `test_art_workers`, `test_chat_reliability` etc.).
- Testes app: `cd app && flutter test` (14 testes) e `flutter analyze`.
- CI (`.github/workflows/ci.yml`): roda testes do servidor (sem arte/GPU),
  `flutter analyze`, `flutter test` e `flutter build web --release
  --no-tree-shake-icons`.
- Build móvel manual (validado nesta máquina):
  ```bash
  ./scripts/stage_mobile_py.sh app/build/mobile_py_src
  cd app
  export SERIOUS_PYTHON_VERSION=3.13 \
         SERIOUS_PYTHON_APP="$PWD/build/mobile_app" \
         SERIOUS_PYTHON_SITE_PACKAGES="$PWD/build/mobile_site"
  dart run serious_python:main package build/mobile_py_src -p Android -r httpx --cleanup
  flutter build apk --release
  ```
- Scripts auxiliares: `seed_dev.py` (banco dev), `clean_test_data.py`,
  `playtest_slice.py`, `narrative_coherence_30.py`, `autonomy_coherence_test.py`,
  `llamacpp.sh`/`llamacpp_shim.py`/`freellmpool_proxy.sh`,
  `set_ollama_env.sh`/`set_ollama_utility.sh`, `comfy_gpu.sh`,
  `gpu_guard_env.sh`/`install_gpu_guard.sh`, `gpu_unlock_bench.py`,
  `import_model.sh`/`import_gguf.sh`, `install_llamacpp.sh`,
  `fix_gpu_split.sh`, `sync_kagesekai_characters.py`,
  `import_narrativa.py`, `import_kagesekai_sprites.py`,
  `seed_kagesekai.py`, `seed_fio_partido.py`, `seed_jardim_dos_prazeres.py`.

---

## 12. Como usar este documento para propor melhorias (guia para o Claude)

### 12.1 Antes de mexer

1. Leia os princípios da seção 2 e o checklist da skill `luminus-rpg`.
2. Rode `cd server && .venv/bin/python -m unittest <módulos relevantes>` e
   `cd app && flutter analyze && flutter test` para ter a linha de base.
3. Localize o módulo pela tabela da seção 5/4; evite alterar `main.py` inteiro
   — prefira funções auxiliares e módulos já existentes.
4. Não exponha `server/.env`, chaves ou dados de sessão em logs/docs.

### 12.2 Onde cada tipo de mudança costuma viver

- **Regra/ficha/dado**: `server/resolution.py` (+ `app/lib/screens/character_form_screen.dart`,
  `app/lib/api.dart` `Character`, tela de ficha em `chat_screen.dart`).
- **Estado/ledger/relações/cenas**: `server/aux.py` (`default_state`,
  `update_state`, `apply_scene`), `server/story_scenes.py`.
- **Prompt/narração**: `server/prompts.py` (e `PROMPT_DO_JOGO.md`), montagem em
  `server/main.py` (`build_context`, `_story_block`, `_memory_cards`).
- **Pós-processamento**: `quality.py`, `guard.py`, `repetition.py`,
  `text_sanitize.py`.
- **Memória/compromissos/consistência/vozes/offscreen**: `knowledge.py`,
  `commitments.py`, `consistency.py`, `world_voices.py`, `offscreen.py`.
- **Chat/NDJSON/endpoints de sessão**: `server/main.py` + `app/lib/api.dart`
  (`chatStream`, `ChatChunk`) + `app/lib/screens/chat_screen.dart`.
- **Imagem/vídeo**: `server/art.py` + endpoints `/api/art/*`, `scene`, `video`.
- **Voz**: `server/tts.py` + `tts_lab/vox_server.py` + app (`_speak` em
  `chat_screen.dart`).
- **Banco/migrações**: `server/db.py` (sempre `_ensure_column` idempotente) e
  `server/sync.py` para `sync_id`.
- **Modo celular**: `mobile/mobile_main.py`, `mobile/shim/*`,
  `app/lib/mobile_mode_io.dart`, `app/lib/main.dart`,
  `scripts/stage_mobile_py.sh`, `scripts/build_apk.sh`.
- **Sincronização**: `server/sync.py`, endpoints `/api/sync/*` (PC em
  `server/main.py`; celular em `mobile/mobile_main.py`), UI em
  `settings_screen.dart` e autoenvio em `home_shell.dart`.
- **UI/visual novel**: `app/lib/screens/chat_screen.dart` (~7k linhas; cuidado
  com regressões de layout), `app/lib/widgets/*`, `app/lib/theme.dart`.

### 12.3 Contratos que não devem quebrar

- NDJSON do chat: status, resolution, delta, replace, done (campos usados por
  `ChatChunk` e `chat_screen.dart`).
- `receipt.as_dict()` / `Receipt` (ficha, dado, relatório, `message_states`).
- `sessions.ledger` JSON (sobrevive a reload; novos campos devem ter default em
  `aux.default_state`/`load_state`).
- Formato de world pack (`luminus-world-pack` v1) e sync pack
  (`luminus-sync-pack` v1); mudanças de versão precisam manter leitura de packs
  antigos.
- API do app (`ApiClient`) e nomes de campos JSON esperados por telas.
- PT-BR e acessibilidade/leitura (fonte Lora, escala de texto em Ajustes).

### 12.4 Áreas com oportunidade de melhoria (ponto de partida)

- **Robustez do fallback celular**: troca PC→celular no meio da sessão,
  reconexão e retomada; timeouts/erros amigáveis quando não há chave DeepSeek;
  armazenamento seguro da chave (flutter_secure_storage).
- **Sincronização**: propagar edições/remoções de personagens/histórias/mundos,
  sincronizar galeria de assets e mídias novas, resolução de conflitos
  guiada na UI, indicador de pendências, compressão/streaming de packs grandes,
  testes de integração HTTP PC↔celular automatizados.
- **Testes**: cobrir `main.py` (rotas de sessão/story/sync) com TestClient,
  testes do shim móvel e do protocolo NDJSON; ampliar a suíte com cenários de
  desconexão do cliente e de retomada do turno em segundo plano
  (`test_sync`, `test_chat_reliability`, `test_chapters` e
  `test_consistency_feedback` já estão em `scripts/tests.sh`/CI).
- **Qualidade de código**: `main.py` muito grande (mistura rotas e helpers);
  extrair serviços (chat pipeline, semântica de sessão, sync) sem mudar
  comportamento; `chat_screen.dart` idem (widgets extraídos); centralizar
  constantes duplicadas de env.
- **Narração/engenharia de prompt**: medir com `evals/` e `playtest_slice.py`;
  revisar orçamento de contexto/cache, planner condicional e resumo; evitar
  regressões de coerência nos testes existentes.
- **Segurança**: revisar `LUMINUS_REQUIRE_ADMIN_KEY`, CORS aberto, exposição de
  rotas na LAN, logs de payload (opt-in), validação de uploads/import packs e
  path traversal em `/art` e mídia do sync.
- **UX/visual novel**: reduzir acoplamento do `chat_screen.dart`, estados de
  carregamento/erro, acessibilidade, desempenho de listas longas e do
  typewriter, narração no celular (vozes/velocidade configuráveis).
- **Operação/GPU**: `gpu_guard` e saúde dos workers, fallbacks de arte/vídeo,
  limpeza de caches (`tts_cache`, `art`), backups e migrações de `data.db`.
- **Documentação**: manter este arquivo sincronizado ao alterar arquitetura,
  schema, endpoints, envs ou o fluxo de sync.

---

## 13. Glossário rápido

- **Ledger**: JSON em `sessions.ledger` com o estado narrativo/mecânico da
  sessão (NR, eixos, cena, inventário, ferimentos, relações, fios, etc.).
- **Recibo**: resultado autorizado de um teste de d20 (rolagem, modificadores,
  CD, resultado, consequências), injetado no prompt e mostrado na UI.
- **NR**: número de relação/afinidade (0–100) usado em testes sociais.
- **Eixos**: `trust`, `intimacy`, `respect`, `tension` (relação com NPC).
- **Destino**: rerrolagem determinística de um teste usando o seed da sessão.
- **Fios/threads**: promessas/objetivos narrativos acompanhados e cobrados.
- **World Voice**: carta, aviso, boato ou relatório com conhecimento limitado.
- **Planner/diretor de cena**: chamada LLM auxiliar que define direção interna
  do turno (não mostrada ao jogador).
- **World Pack**: export/import de um mundo completo (inclui sessões).
- **Sync Pack**: pacote PC↔celular com `sync_id` + mídia + merge/branch.
- **Modo celular**: servidor Python local no APK usado como fallback quando o
  PC não responde, com recursos de GPU desligados e TTS nativo.
- **KAGESEKAI**: origem de histórias/personagens importados (catálogo local e
  sprites de expressão).
- **Luxile**: assistente criativo (tool calling) que propõe alterações.
