# Alterações 2026-12-12 — camada "Kage Sekai pessoal" (fase 1: motor de cenas)

## O que foi adicionado

Motor determinístico de **cenas especiais de vínculo**, para o Luminus rodar
histórias no formato do KAGESEKAI (confiança/tratamento) sem depender do Narrador
para decidir o que acontece.

### `server/story_scenes.py`
- **20 cenas** (9 Lumi, 9 Cinnamon, 2 compartilhadas) com 3 variantes cada
  (Fria / Tensa / Aberta) e uma variante **Recaída** (−1) gerada pela fórmula.
- **Fórmula:**
  ```
  base = 0 (conf < 4) | 1 (4–6) | 2 (7+)
  mod  = −1 (trato ≤ −1) | 0 (0..1) | +1 (trato ≥ +2)
  nivel = clamp(base + mod, −1, 2)
  ```
- **Eixos separados:** `conf` (0–10, por personagem) e `trato` (−3..+3, do jogador).
  Confiança alta com tratamento negativo é um estado válido — e é história de abuso.
- **Elegibilidade:** capítulo, condição (`apagamento>=4`, `conf>=7_sem_transacao`,
  `chuva`, `oferta_qi`, `alimentou_recente`, `trato>=0`, `primeira_noite`), cena não usada,
  romance só com rota compatível.
- **Prioridade:** peso + crise (`apagamento ≥ 7`, `suspeita ≥ 5`).
- **Efeitos:** `conf`, flags, `apagamento`, `suspeita`, `dissonancia`, trava de rota.
- **Escolhas:** `C1` tem `aceitar` (flag `transacao`, permanente) / `recusar` / `humiliar`.
- **Render:** bloco com estrutura obrigatória (abertura sensorial → comportamento →
  eco de flag → gancho) e proibições (não resolver sem o jogador, não declarar
  sentimento sem confiança, não pular a consequência física).

### `server/main.py` — rotas novas
| Método | Rota | Função |
|---|---|---|
| GET | `/api/sessions/{sid}/story` | estado + cena escolhida + elegíveis |
| PATCH | `/api/sessions/{sid}/story` | ajustar `cap`, `trato`, `conf`, `bind`, `route`, `suspeita`, `dissonancia`, `apagamento`, `flags`, `weather`, `oferta_qi` |
| GET | `/api/sessions/{sid}/story/scene` | prévia da cena (não muta) |
| POST | `/api/sessions/{sid}/story/scene/prepare` | marca a cena ativa e devolve o bloco para o prompt |
| POST | `/api/sessions/{sid}/story/scene/resolve` | aplica o efeito (com `choice`) |

- `story_scenes.prompt_block(state)` é injetado no prompt do Narrador quando há
  cena ativa (logo após `aux.relationship_block`).
- Estado persistido no `sessions.ledger` (chave `story`), no padrão do projeto.

### Testes
- `server/test_story_scenes.py` — 20 testes (fórmula, elegibilidade, prioridade,
  efeitos, escolhas, trava de rota, recaída, prepare/resolve).
- `server/test_story_endpoints.py` — 2 testes de fluxo HTTP completo.
- CI atualizado (`test_story_scenes test_story_endpoints`).
- Suíte do servidor: **127 testes OK**.

## Decisões de design

1. **Motor, não prompt.** A cena e a variante são calculadas em Python; o Narrador
   recebe o resultado como bloco autorizado. O LLM não escolhe confiança.
2. **Chaves normalizadas para string** no ledger (JSON converte int → string);
   `bind` resolve `L`/`C` para `character_id`.
3. **Trava de rota só na variante Aberta** (nível 2). A Fria não tranca nada —
   apenas não conquista.
4. **Romance bloqueado por `transacao`** mesmo com confiança 10: é a regra do
   "apodrece, não morre".

## Fase 2 — Stories, UI e semente jogável

### Banco e rotas
- Tabela `stories` (mundo, título, descrição, rating, tags, capa, abertura,
  `cast_ids`, `cast_map`, personagem principal).
- Rotas: `GET/POST /api/stories`, `GET/PUT/DELETE /api/stories/{id}` e
  `POST /api/stories/{id}/start` (cria a sessão já com elenco, abertura e
  `story.bind` preenchido a partir de `cast_map`).

### Auto-resolução
- Quando o turno do Narrador termina e havia cena ativa, o efeito da cena é
  aplicado automaticamente no ledger (confiança, flags, apagamento, suspeita,
  dissonância, trava de rota). Fluxo: preparar → jogar o turno → resolver.

### App Flutter
- Nova aba **Histórias** (`stories_screen.dart`): lista, criação (título,
  descrição, rating, tags, mundo, elenco, primeira mensagem) e "Jogar".
- Botão **História** no app bar do chat: painel com capítulo, rota, confiança de
  Lumi e Cinnamon, tratamento, suspeita, dissonância, apagamento e a cena
  especial do capítulo (variante + botão "Preparar cena").
- `flutter analyze`: sem issues.

### Semente
- `server/seeds/fio_partido.json` (mundo, Lumi e Cinnamon com textos canônicos,
  descrição e rating 18+).
- `server/seed_fio_partido.py`: idempotente; lê a abertura do
  `CAPITULO_01_O_PREGAO.md` quando existe (fallback embutido).
- Já semeado em `data.db` (backup em `/tmp/opencode/`) e em `data.dev.db`.

### Testes
- `test_story_scenes.py` (20), `test_story_endpoints.py` (2),
  `test_stories_endpoints.py` (2).
- Suíte do servidor: **129 testes OK**. CI atualizado.

## Como jogar agora

1. `cd server && ./run.sh` (ou o `start.sh` da raiz) para subir a API.
2. No app: aba **Histórias** → *O Fio Partido* → **Jogar**.
3. No chat: botão **História** no topo → confira os medidores → **Preparar cena**
   quando houver cena elegível → jogue o turno. O efeito aplica sozinho.

## Mídia (capa e retratos)

Gerados no KAGESEKAI (3 imagens, **8,32 Sigil** no total) e trazidos para o servidor:

| Arquivo | Uso | URL local |
|---|---|---|
| `server/art/fio_cover.jpg` | capa da história | `/art/fio_cover.jpg` |
| `server/art/fio_lumi.jpg` | avatar da Lumi | `/art/fio_lumi.jpg` |
| `server/art/fio_cinnamon.jpg` | avatar da Cinnamon | `/art/fio_cinnamon.jpg` |

- `seeds/fio_partido.json` e `seed_fio_partido.py` agora carregam `cover` e `avatar`,
  então reexecutar o seed mantém a mídia.
- API reiniciada (`systemctl --user restart luminus-api`) para carregar as rotas novas.
- Smoke test ao vivo: `POST /api/stories/1/start` → sessão criada; cap. 3 → cena
  **C1 (Fria)** preparada com sucesso; sessão de teste removida.

## Provedores, arte local e segurança (2026-12-13)

### Mapa dos provedores
| Papel | Modelo | Endpoint |
|---|---|---|
| Narrador | `luminus-27b` | Ollama local `127.0.0.1:11436` |
| Planner/guard/capítulos | `qwen38-9b-heretic-q5` | utilitário local `11435` |
| Memória/RAG | `bge-m3` | Ollama local |
| Remoto (opcional) | `deepseek-flash` | OpenAI-compatível |
| Imagem | ComfyUI GPU2 / pollinations | `8188` |

- `GET /api/providers` (novo) mostra narrador, utilitário, DeepSeek, fallback,
  arte e se a chave de admin é exigida.
- `POST /api/providers/test` (novo) testa a chave remota com um prompt mínimo.

### Chaves gratuitas / DeepSeek
O cliente "DeepSeek" fala `POST {url}/chat/completions` (OpenAI). Isso permite
usar **qualquer provedor OpenAI-compatível** só trocando três variáveis:

```
DEEPSEEK_API_KEY=...
LUMINUS_DEEPSEEK_URL=https://openrouter.ai/api/v1   # ou api.groq.com/openai/v1
DEEPSEEK_MODEL=meta-llama/llama-3.3-70b-instruct:free
```

- `LUMINUS_DEEPSEEK_BUDGET_USD=1.00` (teto de gasto, já configurado).
- Para o remoto virar narrador principal: `LUMINUS_SKIP_PRIMARY=1`.
- A chave continua **vazia**: nada é gasto até você colar a sua.

### Segurança
- `LUMINUS_ADMIN_KEY` definida no `.env` e `LUMINUS_REQUIRE_ADMIN_KEY=1` via
  drop-in do systemd (`luminus-api.service.d/override.conf`), então os testes
  não são afetados.
- Middleware novo: `POST/PUT/PATCH/DELETE` exigem `X-Admin-Key`; leitura segue
  aberta. O app manda o header (basta colar a chave em **Ajustes**).
- Verificado ao vivo: GET 200, POST sem chave 401, POST com chave 200.

### Arte local
- Corrigido o caminho do ComfyUI: `LUMINUS_COMFY_FREE_AFTER=0` (não derruba o
  serviço entre gerações), `LUMINUS_COMFY_WAIT=120` (novo env) e
  `LUMINUS_COMFY_UNET=flux1-dev-Q4_K_S.gguf` (o arquivo existente).
- Resultado real: **funciona**, mas leva ~8 min por imagem na 3060 Ti e o
  workflow devolve uma *folha de expressões* (grade de rostos), não um retrato
  único. Para capa/avatar, o caminho do KAGESEKAI continua sendo o melhor.
- Pool secundário (`8189/8190/8191`) segue offline de propósito: as GPUs 0/1/3
  estão com o narrador/utilitário.

### Testes
- `test_llm_deepseek` consertado (a função passou a devolver 4 valores) e
  incluído no CI.
- Suíte do servidor: **147 testes OK**. `flutter analyze` sem issues.

## Utilitário na GPU (2026-12-13)

### O que estava errado
- O modelo utilitário apontava para `qwen38-9b-heretic-q5`, que **não existe** no
  Ollama (o real é `qwen38-9b-heretic:latest`) → toda chamada de planner/guard/
  resumo/RAG tomava 404.
- O `ollama serve` da 11435 carregava **100% na CPU** (`size_vram: 0`), e o
  Luminus então desligava planner/resumo/RAG por design.
- O shim do llama.cpp carregava sempre o `config.env` padrão **depois** do
  arquivo indicado por `LUMINUS_LLAMACPP_CONFIG`, então um segundo shim herdava
  porta, modelo e GPUs do narrador.

### O que foi feito
- 8 referências corrigidas para `qwen38-9b-heretic:latest`.
- `scripts/llamacpp_shim.py`: config explícita agora **substitui** a padrão.
- Novo serviço `luminus-llamacpp-utility.service`:
  - shim em **127.0.0.1:11437**, llama-server em `8200`
  - modelo 9B em `~/.local/share/luminus/llamacpp-utility/model.gguf`
  - **GPU 1+2**, `ctx 8192`, `KV q8_0`, `split layer`
- `server/.env`: `LUMINUS_UTILITY_URL` e `LUMINUS_FALLBACK_URL` → `11437`.

### Estado verificado
| Papel | Modelo | Endpoint | VRAM |
|---|---|---|---|
| Narrador | `luminus-27b` | 11436 | GPU 0,1,3 |
| Utilitário | `qwen38-9b-heretic:latest` | 11437 | GPU 1 (7,6 GB) + GPU 2 (6,5 GB) |

- Warmup final: `main ready, utility ready, error ""`.
- Resposta quente do utilitário: **0,7 s**.
- Suíte: **147 testes OK**.

### Consequência
O utilitário ocupa ~6,5 GB da GPU 2, então **ComfyUI não cabe mais nela**.
Arte local e utilitário na GPU competem pela mesma placa; hoje a escolha é
utilitário ligado + arte pelo KAGESEKAI (que já é o melhor caminho).

## Onda 1 (KAGESEKAI) — implementada

### Backend
- Tabelas **`assets`** (mídia com prompt, seed, custo, rating, dono) e
  **`personas`** (identidade do jogador por história).
- Tabela `stories` ganhou **`visibility`** (private/unlisted/public),
  **`review_state`**, **`synopsis`**, `plays`, `likes`; `sessions` ganhou
  **`story_id`**.
- Rotas: CRUD de `/api/assets` e `/api/personas`, `POST /api/stories/{id}/publish`,
  `POST /api/stories/{id}/cover`, `POST /api/characters/{id}/avatar`,
  `GET /api/costs` e filtro `story_id` em `/api/sessions`.
- A geração de capa e de retratos agora **registra o asset automaticamente**.

### App
- **Página da História** (`story_detail_screen.dart`): capa, sinopse
  (descrição), tags, rating, visibilidade/review, elenco com avatares, sessões
  para continuar, prévia da galeria, jogar/continuar e troca de visibilidade.
- **Galeria** (`gallery_screen.dart`): grade por história/personagem/sessão,
  ações "usar como capa", "usar como avatar" e apagar.
- **Elenco** (`cast_screen.dart`): tela (não mais bottom sheet) com NR e as
  quatro camadas de vínculo por personagem; aberta pelo app bar do chat.
- **Custo visível** no Estúdio: "Custo: grátis (GPU local) · Saldo: N".
- Cartão da história agora abre o detalhe (antes só "Jogar").

### Testes
- `test_assets_personas.py` (4 testes) no CI.
- Suíte do servidor: **151 testes OK**; `flutter analyze` sem issues.

## Próximos passos sugeridos

- Capa gerada por IA para a história (`/api/art/cover` já existe).
- Resolver a cena também pela UI (hoje o resolvedor é automático no fim do turno).
- Segundo arco (capítulos 2–12) importado como capítulos da sessão.

## Mídia do KAGESEKAI + miniaturas (2026-12-13)

- 2 retratos e 20 cenas 18+ trazidos do KAGESEKAI para `server/art/` (1600px,
  4,5 MB no total) e registrados em `assets` (1 capa + 2 retratos + 20 cenas).
- `POST /api/stories/{id}/scene-image` aplica uma imagem como fundo da sessão
  mais recente; a galeria ganhou a ação "Usar como cena do capítulo".
- `server/thumbs.py`: miniaturas 360px em `art/thumbs/`, geradas sob demanda e
  cacheadas. `/api/assets` devolve `thumb`; a galeria usa a miniatura (14 KB em
  vez de 237 KB por cena).

## Identidade visual KAGESEKAI (2026-12-14)

- Paleta alinhada: fundo `#0B0719`, primária `#A855F7`, destaque `#F0ABFC`,
  superfícies e borda mais violeta; texto e muted levemente aquecidos.
- Nova `splash_screen.dart`: campo de estrelas, círculo mágico em perspectiva
  girando, 12 runas com brilho, brasas, logotipo LUMINUS pulsando, barra de
  carregamento e frases alternando (Abrindo o portal / Invocando sua história /
  Cruzando o limiar). Entra 2,4 s e faz fade para o Bootstrap.
