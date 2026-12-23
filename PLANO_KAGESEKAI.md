# Luminus × KAGESEKAI — o que falta e o que já é melhor

Comparação feita a partir do que o KAGESEKAI expõe (MCP: 32 tools) e do que o
Luminus já tem hoje (`server/main.py`, `app/lib`). O Luminus é **mais profundo no
motor** (d20, ledger, RAG, consistência, diretor, capítulos) e **mais raso no
produto** (vitrine, mídia, publicação). O objetivo aqui é fechar a lacuna de
produto sem perder o que já é melhor.

---

## 1. O que o KAGESEKAI tem e o Luminus não tem

| KAGESEKAI | Luminus hoje |
|---|---|
| Página da storyline (capa, sinopse, elenco, codex, capítulos, stats) | só lista + botão Jogar |
| Galerias de mídia por personagem/história (imagem, vídeo, música) | `art/` solto + `characters.portraits` JSON |
| Rating explícito (SFW/M17/18+) e revisão antes de publicar | `stories.rating` existe, sem gate nem revisão |
| Personas (o jogador como personagem persistente) | só `sessions.protagonist_id` |
| Voz por personagem com preview | TTS existe no backend, escolha de voz escondida |
| Descoberta (explore, busca, tags, coleções) | nada |
| Publicação em ondas + revenue share | nada (é pessoal, por design) |
| Custo visível antes de gerar (Sigil) | `mana` existe, sem UI de custo |

## 2. O que o Luminus já tem melhor

- **Motor determinístico** (d20, seed por turno, recibo autorizado) — o Kagesekai
  deixa o LLM narrar sem motor.
- **Estado persistido** (ledger, ferimentos, inventário, fios, compromissos,
  consistência, worldcheck) — muito além de "chat com personagem".
- **RAG local** (bge-m3 + FTS) e memória de sessão.
- **Diretor/offscreen/event arbiter** e capítulos automáticos.
- **Custos locais** (GPU própria, sem Sigil).
- **Motor de cenas especiais** (confiança/tratamento, 20 cenas) — não existe lá.

---

## 3. Melhorias gráficas (app Flutter)

### Onda 1 — barato e de alto impacto
1. **Página da História** (`story_detail_screen.dart`): capa grande, sinopse,
   rating/tags, elenco com avatares, codex resumido, capítulos e
   **Jogar / Continuar**. Hoje a lista só tem um card e um botão.
2. **Galeria por personagem/história** (`gallery_screen.dart`): grade com
   filtro (retrato/cena/capa), autor, prompt, seed, custo; ações "usar como
   capa", "usar como avatar", "baixar", "apagar". Backend já tem
   `/api/art/gallery`; falta escopo por dono.
3. **Painel de elenco e relações** (tela, não bottom sheet): retratos,
   confiança/intimidade/respeito/tensão por NPC, último marco.
4. **Custo visível**: mostrar mana/Sigil e o custo estimado no botão de gerar
   (capas, retratos, TTS), com confirmação.
5. **Empty states e onboarding**: sem GPU, sem chave de admin, sem história,
   sem elenco — cada um com a ação certa.

### Onda 2 — a "cara" de visual novel
6. **Modo cena**: fundo da cena (`scene_image` já existe), retratos dos
   presentes, caixa de diálogo com nome, e transição ao trocar de lugar. O chat
   textual continua como modo leitura.
7. **Player de áudio**: trilha/ambiente por cena + efeitos, com volume e mute
   (backend já tem TTS e vozes de sessão).
8. **Voz por personagem**: escolher voz, ouvir preview, e o TTS por fala usar a
   voz do personagem que fala (hoje é global).
9. **Editor de codex/lorebook**: CRUD de entradas com tags, âncoras e prévia do
   que o Narrador vê.
10. **Explorar/buscar**: filtros por tag, rating e mundo na aba Histórias;
    busca global em mensagens, codex e personagens.

### Onda 3 — polimento
11. **Tipografia e leitura**: tamanho de fonte, entrelinha, contraste e largura
    de coluna persistentes.
12. **Coleções/estantes**: agrupar histórias e personagens.
13. **Acessibilidade**: semântica nos botões, contraste AA, alvos ≥ 44 px.

---

## 4. Melhorias internas

### Onda 1 — fundação de produto
1. **Media store unificado**: tabela `assets` (tipo, dono, história, personagem,
   prompt, seed, custo, rating, arquivo). Hoje: arquivo em `art/` + JSON em
   `characters.portraits`, sem metadados nem busca.
2. **Personas**: tabela `personas` (nome, aparência, ficha) ligada à história e
   à sessão; o jogador deixa de ser só "protagonist_id".
3. **Stories 2.0**: `visibility` (privada/não listada/pública), `review_state`,
   `synopsis`, `codex`, `stats` (plays/likes) e `published_at`.

### Onda 2 — qualidade e controle
4. **Gate de rating**: lint que compara texto/capa/tags contra o tier declarado
   (nudez, violência, menor, copyright) e bloqueia publicação incoerente.
5. **Lorebook versionado**: versões do codex com diff e rollback (o Narrador lê
   a versão ativa).
6. **Custos por sessão**: tokens, USD (quando remoto), segundos de GPU e
   orçamento por história, com corte automático.
7. **Roteamento por tarefa na UI**: narrador/planner/guard por provedor, com
   fallback declarado e teste de chave (`/api/providers/test` já existe).

### Onda 3 — escala e operação
8. **Replay e branches**: reexecutar uma cena com a mesma seed e comparar;
   `parent_id`/`branch_from` já existem, falta UI.
9. **Export/publish**: pacote da história (JSON + markdown + mídia) para backup
   ou para colar no KAGESEKAI; importar de volta.
10. **Busca global com FTS** (mensagens já indexadas; faltam codex, personagens
    e histórias).
11. **Observabilidade**: histórico de GPU/turno, alerta de degradação
    (planner off, utility em CPU, VRAM baixa).
12. **Testes de widget** no app (hoje só `flutter analyze`).

---

## 5. Roadmap sugerido

| Onda | O que entra | Por quê |
|---|---|---|
| **1** (produto) | Página da história, galeria, painel de elenco, custo visível, empty states, media store, personas, stories 2.0 | transforma a lista atual em plataforma |
| **2** (experiência) | Modo cena, áudio/voz por personagem, codex editor, explorar/busca, gate de rating, custos | dá a "cara" de visual novel e o controle editorial |
| **3** (escala) | Replay/branches, export/publish, FTS global, observabilidade, testes de widget | operação e portabilidade |

**Critério de aceite da Onda 1**: abrir uma história mostra capa, elenco e codex;
"Jogar" leva ao chat; a galeria mostra tudo o que foi gerado com custo e ações;
cada geração avisa o custo antes; e nada quebra com banco vazio ou GPU off.
