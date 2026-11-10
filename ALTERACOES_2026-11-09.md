# Alterações — 2026-11-09 — P2-06 Destino (1 rerrolagem por capítulo)

O último item pendente do P2: o jogador pode gastar uma rerrolagem por
capítulo. O motor continua sendo a fonte da verdade — a prosa é reescrita a
partir do novo recibo autorizado, e as duas rolagens ficam registradas.

## O que mudou

### Motor (`server/resolution.py`)

- `_outcome_for` e `_compose_receipt` extraem o cálculo de resultado usado por
  `resolve`, evitando duplicar as faixas de crítico/parcial/falha.
- `reroll(receipt, chapter)` deriva a nova rolagem de
  `"{recibo.seed}:destino:{capítulo}"` — determinística por ação + capítulo.
  Mantém CD, modificador, atributos e camada situacional; só o d20 muda.
- `Receipt.destiny_of` registra a seed descartada; o bloco autorizado avisa ao
  narrador que a rolagem anterior não deve aparecer na prosa.

### Estado (`server/aux.py`)

- `destiny_status(state, chapter)` e `use_destiny(...)`: disponibilidade por
  capítulo e registro de `{original, reroll}` em `state.destiny.rerolls`
  (últimos 4). Fechar o capítulo muda a chave e renova o uso.

### API (`server/main.py`)

- `POST /api/sessions/{sid}/destiny`: exige que o último turno tenha teste e que
  o último teste corresponda à última ação; devolve 409 no segundo uso do
  capítulo. Restaura o snapshot do turno, apaga a resposta antiga, guarda a
  rerrolagem em `pending_resolution` e atualiza o ledger.
- `GET /chapter_status` passa a devolver `destiny` (`chapter`, `used`,
  `available`).
- O chat `regen` reaplica o recibo pendente sem rolar de novo (fluxo P2-05).

### App (`app/lib/api.dart`, `app/lib/screens/chat_screen.dart`)

- `ApiClient.destiny`.
- `_destiny` carregado por `/chapter_status`; o botão “Usar o Destino · 1 por
  capítulo” aparece no recibo do último teste e no menu da mensagem.
- Ao usar: anima o novo d20 (`_showDice`), remove a resposta antiga e reescreve
  via `regen`. O cartão mostra “Destino · rolagem anterior descartada”.

## Compatibilidade

- Sem migração: `destiny` e `pending_resolution` vivem no ledger já existente.
- Clientes antigos ignoram os campos novos; `resolution` continua com o mesmo
  formato.
- O determinismo normal (`sessão:turno:sequência:intenção`) não muda; a
  rerrolagem usa um namespace próprio e não consome `roll_seq` extra.

## Testes

```
cd server && .venv/bin/python -m unittest test_resolution test_character_attributes \
  test_chat_features test_features_integration test_aux_scene test_world_pack \
  test_packages test_quality test_offscreen test_world_voices test_npc_forge \
  test_guard test_chat_regen test_destiny
# 100 testes OK

cd app && flutter analyze   # No issues found
cd app && flutter test      # 8/8
```

---

## P2-07 — paridade visual do protagonista (2026-11-09)

A avaliação da ficha mostrou que o NPC Keiko tinha retrato e o protagonista
Setaro só um monograma: o jogador ficava sem rosto na cena.

- `chat_screen.dart`: o cabeçalho da cena (modo Leitura) usa `LuminusAvatar`
  com o retrato do protagonista; a ficha ganhou “Gerar retrato” quando o avatar
  está vazio, reaproveitando `/characters/{cid}/portraits` (o servidor já
  aceitava qualquer `kind` e grava `neutral` como avatar).
- `characters_screen.dart`: o menu rápido do card passou a oferecer “Gerar
  retratos” e “Identidade visual” também para protagonistas (antes só via
  long-press).
- Sem mudança de servidor, banco ou contrato; quando não há arte, o medalhão com
  a inicial continua sendo o fallback.

Testes: `flutter analyze` limpo e `flutter test` 8/8.

---

---

## Ciclo de validação (2026-11-09)

- **Playtest reproduzível:** `scripts/playtest_slice.py` cria sessão em banco
  temporário, joga 10 turnos e grava `evals/playtest_*.md/json` com latência,
  % de dado, erros e fricções. Rodada mista: 30% de dado, 0 erros, p95 127 s.
- **Fricção corrigida:** planejador pagava 45 s de timeout por turno quando o
  modelo utilitário não respondia. Agora, após 2 timeouts seguidos, entra em
  cooldown de 300 s (`LUMINUS_PLANNER_COOLDOWN`).
- **Telemetria:** tabela `session_events` + `GET /sessions/{sid}/report` com
  turnos, rolagens, regens, destino, contradições, latência p95 e lacuna de
  retomada. Sessões antigas caem no fallback de seeds/mensagens.
- **App:** `SessionReport` e item “Relatório da sessão” no menu do chat.
- **Banco dev:** `scripts/seed_dev.py` cria `server/data.dev.db` idempotente;
  `scripts/clean_test_data.py` remove “Mundo Teste”/“Teste” com backup SQLite.
  Limpeza aplicada: 18→2 mundos, 48→11 personagens, 9→4 sessões, backup
  `data.db.bak-clean-20261109-235321`.
- **CI:** `.github/workflows/ci.yml` (testes do servidor, `flutter analyze/test`
  e build web) e `scripts/tests.sh` para o gate local.

## Próximo

- Luminus: P2 restante (Painel do Diretor editável, combate opcional, mapa de
  relações e snapshots). O trabalho foi pausado para retomar o **RPG Gwang 3D**
  (`~/Documentos/rpg-gwang-3d`), conforme pedido.
