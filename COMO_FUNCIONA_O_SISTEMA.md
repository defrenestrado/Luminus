# Como o Luminus funciona

Documento de visão geral do sistema em dezembro/2026. O Luminus é um RPG narrativo local com app Flutter (Android/Web), API FastAPI em Python, narrativa gerada pela API da DeepSeek, histórias e personagens persistidos em SQLite, imagens/vídeos via ComfyUI em múltiplas GPUs e narração por voz com VoxCPM2.

## Visão geral

```text
Celular / navegador (Flutter)
        │  HTTP (JSON + streaming NDJSON)
        ▼
API FastAPI  ── 127.0.0.1:5111 ──────────────┐
        │                                    │
        ├──► DeepSeek API (deepseek-flash)   │  narração, diretor de cena,
        │                                    │  resumo, escolhas, prompts de arte
        ├──► SQLite (server/data.db)         │  sessões, mensagens, elenco,
        │                                    │  histórias, fatos, memória
        ├──► ComfyUI workers (GPUs 0/2/3)    │  imagens e vídeos
        ├──► VoxCPM2 :3905 (GPU 1)           │  voz PT-BR natural
        └──► arquivos estáticos /art e /dist │  imagens, áudios, APK, web
```

## Componentes

### 1. App Flutter (`app/`)

Cliente do jogo, compilado para Android (APK) e Web.

- `lib/screens/`: telas de histórias, sessões, personagens, elenco, lugares, chat, estúdio de imagens, galeria e ajustes.
- `lib/screens/chat_screen.dart`: tela principal da visual novel. Tem modos cena/leitor/mesa, retrato de quem fala, texto em máquina de escrever (`lib/widgets/typewriter_text.dart`), narração automática, botões de imagem/vídeo, resumo e escolhas.
- `lib/api.dart`: cliente HTTP da API, com descoberta do servidor na rede local e streaming do chat.
- `lib/net/udp_discovery*.dart`: descoberta automática do PC na rede Wi-Fi.
- `lib/updater*.dart`: verificação de nova versão do APK.
- `lib/widgets/scene_video_dialog.dart`: player de vídeo da cena.
- `lib/screens/image_studio_screen.dart` e `gallery_screen.dart`: geração livre de imagens e galeria com imagens/vídeos.

A narração usa `audioplayers`; o som ambiente automático foi desligado. O texto é revelado a ~15 caracteres por segundo, com pausas em pontuação; tocar no texto completa a revelação.

### 2. API FastAPI (`server/main.py`)

Servidor principal em `http://0.0.0.0:5111` (~113 rotas `/api/...`).

Grupos principais de endpoints:

- `POST /api/sessions`, `GET /api/sessions/{id}/messages`, `POST /api/sessions/{sid}/chat` (streaming NDJSON), `POST .../regen`, `.../opening`, `.../summarize`, `.../choices`, `.../branch`, `.../rewind`, `DELETE /api/sessions/{sid}`.
- `/api/stories`, `/api/characters`, `/api/worlds`, `/api/places`, `/api/cast`: catálogo e criação de conteúdo; histórias KAGESEKAI importadas.
- `POST /api/sessions/{sid}/scene`, `POST /api/sessions/{sid}/video`: ilustração da cena e vídeo cinematográfico.
- `POST /api/art/free` (imagem livre), `/api/art/identity`, `/api/art/status`: estúdio de imagens.
- `POST /api/tts`, `GET /api/voices`: síntese de voz.
- `/api/health`, `/api/warmup`, `/api/deepseek`, `/api/metrics`: diagnóstico e controle.
- `/art/...`: imagens, áudios e documentos gerados; `/web/...`: versão web (quando publicada).

### 3. Modelo de linguagem (`server/llm.py`)

O narrador principal é a API remota **DeepSeek** (`deepseek-flash`, forçada por `LUMINUS_DEEPSEEK_FORCE=1`). Ollama/llama.cpp locais não são iniciados nesse modo, deixando as GPUs livres para imagem, vídeo e voz.

Além da narração, a DeepSeek atende chamadas auxiliares: diretor de cena (planner), criação de NPCs, títulos, escolhas, resumo/recap, consistência e prompts de imagem/vídeo.

### 4. Banco de dados (`server/data.db`)

SQLite com o schema em `server/db.py`. Tabelas principais:

- `stories`: histórias, sinopse e JSON `narrative` (regras, arcos, lore, economia, capítulos).
- `characters`, `worlds`, `places`, `world_facts`, `personas`: mundo e personagens.
- `sessions`: sessão de jogo, personagem principal, protagonista, `story_id`, `ledger` (estado), `summary` e `summarized_until`, `turn_count`, imagens/vídeos da cena.
- `messages`: histórico do chat; `messages` antigas podem ser substituídas pelo resumo manual.
- `session_cast`: elenco secundário presente na sessão.
- `threads`, `commitments`, `entity_facts`, `message_states`, `consistency_checks`, `world_voices`, `session_events`, `chat_requests`: estado narrativo, compromissos, memória, consistência e carteira de cartas/rumores.
- `assets`: arquivos gerados na galeria.

Backups manuais ficam em `server/data.db.bak-*`; o banco de desenvolvimento/teste é `server/data.dev.db`.

### 5. Motor narrativo (`server/`)

- `prompts.py`: todos os prompts (narração, abertura, escolhas, resumo, planner, criação de ficha, arte, vídeo). O guia principal atual é `STYLE_GUIDE` (versão enxuta em PT-BR + bloco `REGRAS EXTRAS`). O documento completo está em `PROMPT_DO_JOGO.md`.
- `aux.py`: ledger factual, gate de conhecimento, escalator e arbiter; atualiza o estado a partir do plano do diretor e dos eventos do turno.
- `resolution.py`: resolução determinística de ações incertas com d20 + modificador x CD e seed da sessão. O resultado vira um "recibo de rolagem" injetado no prompt.
- `quality.py`: pós-processamento local da narração (parágrafos, lógica material, remoção de frases sem sentido) sem chamar modelo.
- `guard.py`: guarda pós-geração (anti-puppeting, anti-vazamento, repetição); em violação pode reescrever trecho via modelo utilitário.
- `repetition.py`: detecta frases/imagens repetidas nas últimas respostas.
- `knowledge.py`: extrai fatos para `entity_facts` (memória em grafo).
- `commitments.py`: compromissos narrativos (threads) e auditoria de cumprimento.
- `offscreen.py`: vida de NPCs fora de cena entre turnos (injetada como rumor/contexto).
- `consistency.py`: checagem de coerência com fatos estabelecidos.
- `world_voices.py`: cartas, avisos e boatos com conhecimento limitado.
- `story_scenes.py`: motor determinístico de cenas de vínculo (confiança x tratamento).
- `npc_forge.py`: criação profunda de NPCs (Pensador → Juiz → Síntese).
- `text_sanitize.py`: limpa vazamento de instruções de prompt em fichas.
- `gpu_guard.py`: vigia de GPUs e seleção de modelo/fallback.
- `assistant.py`: Luxile (assistente criativa via tool calling da DeepSeek); propostas viram cartões com Aplicar/Descartar. Inclui ferramentas para listar/ler personagens do KAGESEKAI e propor a conversão deles em NPC narrativo (entra no elenco) ou jogador/protagonista da sessão.
- `kagesekai.py`: catálogo local dos personagens do KAGESEKAI (`seeds/kagesekai/characters.json`) e conversão automática da ficha para o formato do Luminus; `sync_kagesekai_characters.py` atualiza o catálogo pelo MCP do KAGESEKAI.
- `import_narrativa.py`, `seed_*.py`: importação e seeds de mundos/histórias (incluindo KAGESEKAI).

### 6. Prompts, cache e memória

A montagem do prompt foi separada em **prefixo estável** e **cauda dinâmica** para maximizar o cache de prefixo da DeepSeek:

- **Mensagem `system` (estável dentro da cena/capítulo):** `STYLE_GUIDE` + regras extras, blocos fixos de interpretação, ficha do NPC principal, ficha do protagonista, mundo, história (`_story_block`: sinopse, regras do JSON `narrative`, economia, capítulo atual), capítulos anteriores e resumo (`summary`).
- **Histórico:** mensagens com `id > summarized_until`, sem alterações retroativas.
- **Cauda dinâmica (no fim da última mensagem do jogador):** camadas de estado/relação, cartões de memória do elenco, ambiente atual, bloco de repetição (últimas 3 respostas), busca por memória (FTS), RAG (quando ativo) e instruções do turno (OOC, continuar cena, direção do planner, recibo de rolagem, eventos, ledger).

Assim, o histórico e as fichas permanecem no prefixo cacheado; apenas a cauda muda a cada turno (o log `logs/deepseek_usage.jsonl` e `/api/sessions/{sid}/stats` mostram `cache_hit_tokens`).

**Resumo automático:** `LUMINUS_SUMMARIZE_AUTO=1` dispara em segundo plano, ao fim do turno, `_maybe_summarize` quando há mais de `LUMINUS_SUMMARIZE_AFTER` mensagens pendentes (padrão 40 ≈ 20 turnos). O resumo preserva fatos, relações, segredos, prazos e recursos; os fatos extraídos continuam à parte em `entity_facts`. O botão **Resumir narrativa** faz o mesmo manualmente via `/api/sessions/{sid}/summarize`. `LUMINUS_PROMPT_BUDGET_CHARS=4000000` e `LUMINUS_HISTORY_CAP=0` deixam o orçamento de contexto amplo.

**Planner (diretor de cena):** `LUMINUS_PLANNER_MODE` controla quando ele roda:

- `always`: todo turno (mais lento e mais caro);
- `conditional` (padrão atual): primeiro turno/cena, cenas encerradas, continuar/regenerar, ações que mudam de lugar e a cada `LUMINUS_PLANNER_EVERY` turnos (padrão 4);
- `off`: nunca.

**Telemetria por turno:** cada turno grava em `session_events` tempo total, tempo até a primeira palavra, tempo do planner, tokens de entrada/saída, tokens de cache e custo aproximado. `/api/sessions/{sid}/stats` agrega médias e taxa de cache; `/api/metrics` e `/api/health` expõem métricas globais. O app mostra um painel **Desempenho e custo** em Ajustes.

### 7. Imagem e vídeo (`server/art.py` + ComfyUI)

- Provedor principal: ComfyUI local, com pool de workers em `LUMINUS_COMFY_POOL`:
  - `:8189` → GPU 0 (RTX 3060 Ti, `luminus-comfy-gpu0`);
  - `:8188` → GPU 2 (RTX 3060 Ti, `luminus-comfy`);
  - `:8191` → GPU 3 (RTX 2060 12 GB, `luminus-comfy-gpu3`).
- O pool escolhe o worker livre, com tentativas, cooldown e fallback.
- Modelos: **Flux** (`flux1-dev-Q4_K_S` gguf) para cenas/estilo pintura; **Animagine XL 4.0** para keyframe anime/adulto; **Lustify SDXL** para fotorreal adulto.
- Imagem de cena: prompt montado com direção da DeepSeek (ou local), identidade visual estável do personagem por seed/nome, dimensões `LUMINUS_SCENE_WIDTH/HEIGHT` e pós-processamento opcional.
- Vídeo: **LTX-Video 2B 0.9.8 distilled fp8**, modo cinematográfico padrão (`LUMINUS_VIDEO_MODE=cinematic`): gera keyframe Animagine XL 1216x704 e anima via I2V (strength 0.95, 1024x576, 24 fps, 10 steps, CRF 20, 5 s).
- Imagem livre: `/api/art/free` aceita prompt, estilo, seed, `enhance` (usa DeepSeek para enriquecer o prompt) e variantes.

### 8. Voz (`server/tts.py` + `luminus-voxcpm.service`)

- Voz padrão: `voxcpm/default` (`LUMINUS_TTS_VOICE`), servida pelo VoxCPM2 em `http://127.0.0.1:3905` (`/health`, `/voices`, `/tts`).
- O serviço prefere a GPU 1 (RTX 3060 Ti) e usa a GPU 0 como fallback; consome ~5–7 GB de VRAM e não deve dividir a placa com imagem/vídeo.
- `LUMINUS_VOXCPM_SPEED=0.75` deixa a fala 25% mais lenta.
- O servidor `tts_lab/vox_server.py` divide textos longos em blocos de 220 caracteres com pausa de 0,12 s, usa `optimize=False` e `expandable_segments` para evitar OOM.
- Erros do Vox **não** caem silenciosamente em Kokoro/XTTS; o app mostra aviso e o timeout de TTS é de 5 min. Backends de fallback (kokoro, xtts, voicestudio, piper) continuam disponíveis apenas quando selecionados explicitamente.
- Cache de áudio em `server/tts_cache/` inclui `speed` no hash.

## Fluxo de um turno de chat

1. App envia `POST /api/sessions/{sid}/chat` com a ação do jogador.
2. API carrega sessão, NPC, protagonista, elenco, mundo e `state`.
3. Se habilitado e necessário pelo modo do planner (`conditional`/`always`), o **diretor de cena** (DeepSeek) gera uma direção interna, com timeout de 45 s. No modo `conditional`, turnos sem mudança de cena/ação especial pulam essa etapa, reduzindo muito o tempo até a primeira palavra e o custo.
4. `aux.update_state` atualiza estado/eventos; `resolution.resolve` rola d20 quando a ação é incerta e gera recibo.
5. O prompt é montado (guia + história + fichas + memória + histórico + direção + recibo).
6. DeepSeek responde em streaming; a API envia NDJSON com `delta`, `status`, `resolution` e o objeto final `done` (eixos, vínculo, compromissos, cena, humor, etc.).
7. Pós-processamento: `quality`, `guard`, `repetition` e sanitização; mensagens são salvas no SQLite. Em segundo plano rodam a extração de fatos (`knowledge.auto_extract`), o resumo automático (se passar do limite) e a indexação/consistência quando configuradas.
8. O app revela o texto com máquina de escrever. Com narração automática ligada, o app chama `/api/tts` em paralelo e pausa a revelação enquanto o áudio é gerado, retomando junto com a voz para manter o ritmo sincronizado.
9. Opcionalmente: escolhas, imagem da cena, vídeo, recibo de rolagem (d20 + atributo + sorte + situação x CD), checagem de consistência e novas cartas/rumores.

## GPUs e serviços

Máquina atual: 4 placas (3x RTX 3060 Ti 8 GB + 1x RTX 2060 12 GB).

| GPU | PCI | Placa | Uso principal | Serviço |
|-----|-----|-------|---------------|---------|
| 0 | `01:00` | RTX 3060 Ti 8 GB | ComfyUI worker `:8189`; fallback do Vox | `luminus-comfy-gpu0.service` |
| 1 | `02:00` | RTX 3060 Ti 8 GB | VoxCPM2 `:3905` | `luminus-voxcpm.service` |
| 2 | `05:00` | RTX 3060 Ti 8 GB | ComfyUI worker `:8188` | `luminus-comfy.service` |
| 3 | `09:00` | RTX 2060 12 GB | ComfyUI worker `:8191`; fallback XTTS da API | `luminus-comfy-gpu3.service` |

Serviços systemd de usuário:

- `luminus-api.service`: FastAPI em `:5111` (com `CUDA_VISIBLE_DEVICES=3`).
- `luminus-voxcpm.service`: VoxCPM2 em `:3905`.
- `luminus-comfy-gpu0.service`, `luminus-comfy.service`, `luminus-comfy-gpu3.service`: workers ComfyUI.
- `luminus-apk.service`: servidor HTTP `:8000` para `dist/`.
- `luminus-build.service`: watcher de build automático do APK.
- `luminus-gpu-stability.service`: persistência de modo e tentativa de ASPM performance (não resolve falha física de alimentação).
- `luminus-llamacpp*.service` / `luminus-comfy-gpu1.service`: existem no diretório, mas não são usados no fluxo atual.

Instabilidade conhecida: quedas recorrentes com `Xid 79` e `Xid 154` (GPU caindo do barramento, exigindo reboot) foram diagnosticadas como problema físico de alimentação/fonte/cabos/riser, não de software. Se ocorrerem, verificar `journalctl -k | grep Xid` e `nvidia-smi`.

## Portas e endereços

- API do jogo: `http://<IP>:5111` (local `127.0.0.1:5111`).
- Download do APK/web: `http://<IP>:8000` (`dist/luminus.apk`, `dist/web/`).
- VoxCPM2: `http://127.0.0.1:3905`.
- ComfyUI: `127.0.0.1:8189` (GPU0), `8188` (GPU2), `8191` (GPU3).
- **Segurança:** com `LUMINUS_REQUIRE_ADMIN_KEY=1` (ativo), toda rota mutante (`POST`, `PUT`, `PATCH`, `DELETE`) exige o cabeçalho `x-admin-key` igual a `LUMINUS_ADMIN_KEY`. O app envia a chave salva em Ajustes → Administração; a rota `GET /api/auth/status` confere se a chave configurada é válida. Rotas de leitura e arquivos `/art` continuam abertas na rede local. Recomenda-se também trocar a senha sudo que foi exposta e manter a chave longa/aleatória.

## Como subir e compilar

```bash
# Subir API + servidor de APK (e Ollama, se não estiver em modo DeepSeek)
./start.sh

# Serviços de usuário (caso estejam parados)
systemctl --user start luminus-api luminus-voxcpm \
  luminus-comfy-gpu0 luminus-comfy luminus-comfy-gpu3

# Build do APK release (publica em dist/ e instala via ADB se houver celular)
./scripts/build_apk.sh

# Build web (publica em dist/web)
./scripts/build_web.sh
```

O script `scripts/watch_apk.py` (serviço `luminus-build`) monitora mudanças no app para recompilar o APK automaticamente.

## Configuração (`server/.env`)

O `.env` guarda segredos e ajustes. Principais grupos de variáveis:

- **DeepSeek**: `DEEPSEEK_API_KEY`, `LUMINUS_DEEPSEEK_MODEL=deepseek-flash`, `LUMINUS_DEEPSEEK_FORCE=1`, `LUMINUS_DEEPSEEK_THINKING=0` (pensamento desligado; envia `thinking: {type: disabled}`).
- **Motor narrativo**: `LUMINUS_PLANNER_MODE=conditional`, `LUMINUS_PLANNER_EVERY=4`, `LUMINUS_PLANNER_TIMEOUT=45`, `LUMINUS_SUMMARIZE_AUTO=1`, `LUMINUS_SUMMARIZE_AFTER=40`, `LUMINUS_RESOLUTION=1`, `LUMINUS_OFFSCREEN=1`, `LUMINUS_QUALITY_MODE=max`, `LUMINUS_PROMPT_BUDGET_CHARS`, `LUMINUS_HISTORY_CAP`, `LUMINUS_RAG`.
- **Arte**: `LUMINUS_ART_PROVIDER=comfyui`, `LUMINUS_COMFY_POOL`, `LUMINUS_ADULT_CHECKPOINT`, `LUMINUS_PHOTOREAL_CHECKPOINT`, `LUMINUS_SCENE_WIDTH/HEIGHT`, `LUMINUS_VIDEO_*`.
- **Voz**: `LUMINUS_TTS_VOICE="voxcpm/default"`, `LUMINUS_VOXCPM_URL`, `LUMINUS_VOXCPM_SPEED=0.75`, `LUMINUS_VOXCPM_TIMEOUT`.
- **Criação de NPCs**: `LUMINUS_NPC_USE_DEEPSEEK=1`, `LUMINUS_NPC_DEEPSEEK_MODEL=deepseek-flash`, `LUMINUS_NPC_*`.
- **Administração**: `LUMINUS_ADMIN_KEY` (usada em cabeçalho `x-admin-key`) e `LUMINUS_REQUIRE_ADMIN_KEY=1` (exige a chave em toda escrita).

Não exponha o conteúdo do `.env` em logs, prints ou chats.

## Documentos relacionados

- `PROMPT_DO_JOGO.md`: montagem completa do system prompt e todos os prompts auxiliares (também em `http://<IP>:5111/art/PROMPT_DO_JOGO.md`).
- `PLANO_KAGESEKAI.md`: integração das histórias KAGESEKAI.
- `AVALIACAO_NARRADOR.md`: avaliação de qualidade do narrador.
- `ALTERACOES_*.md`: histórico de mudanças por data.
- `server/test_*.py`: suíte de testes (motor, chat, arte, resolução, vozes, etc.).
