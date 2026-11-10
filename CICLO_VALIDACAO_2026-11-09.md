# Ciclo de validação e retomada — 2026-11-09

> **Objetivo:** sair do modo “feature-driven” e provar o loop com evidência de jogo
> antes de retomar o P2. Este arquivo é o checklist executável do ciclo.

**Escopo:** uso pessoal, local-first, sem loja/monetização/UGC (ver
`MELHORIAS_DESIGN.md`). Playtest, versionamento, QA e telemetria valem;
práticas de loja/marketing não se aplicam.

## KPIs do ciclo (seção 12 do design)

| KPI | Meta | Como medir |
|---|---|---|
| Tempo para retomar | < 10 s (servidor quente) | p95 de `narration_seconds` + primeiro token |
| Turnos por sessão | 10+ | contagem de mensagens do jogador |
| Turnos sem digitar | > 80% | escolhas/verbos vs. texto livre (amostra manual) |
| Frequência de dado | 15–35% dos turnos | `rolls / turns` |
| Regenerações | < 10% das respostas | `regens / respostas` |
| Contradições de recibo | 0 por sessão | `consistency_checks.ok=0` + checagem de recibo |
| Sensação subjetiva | “quero continuar amanhã” | nota 1–5 no playtest |

## Status

| Passo | Status |
|---|---|
| 1. Playtest do vertical slice | concluído (sem device; API/web) |
| 2. Telemetria local + relatório | concluído |
| 3. Banco dev + seed + limpeza | concluído |
| 4. Git (commits/tags) + CI | concluído |
| 5. 3–5 testes de widget | concluído (feito junto do passo 2) |
| 6. Retomar P2 (Diretor editável) | adiado — foco muda para o RPG Gwang 3D |

---

## Passo 1 — Playtest do vertical slice

**Objetivo:** jogar ~10 minutos/10 turnos em 3 sessões e registrar fricção.

**Tarefas**
- [x] Confirmar o alvo real (APK + device/emulador). **Bloqueado:** sem device
      no `adb` e sem system image/emulador instalado; usei a build web + API
      como proxy e registrei o bloqueio.
- [x] Rodar o harness `scripts/playtest_slice.py` em banco temporário
      (`LUMINUS_DB=/tmp/opencode/luminus_playtest.db`, porta 5113).
- [x] Jogar 3 sessões: 2 novas (10 turnos cada) + históricas 6 e 9.
- [x] Registrar: turnos, % de dado, regenerações, latência, contradições,
      erros e fricções de UX.

**Aceite:** relatório em `evals/playtest_20261109_233604.md` com os KPIs e uma
lista priorizada de fricções.

**Evidência e achados**
- **Run 1 (ações sociais):** 10 turnos, **0/10 dados (0%)**, 10 respostas,
  0 erros, latência média 43,5 s / p95 76,4 s. O plano narrativo ficou bom
  (coerência de cenário e personagem), mas o d20 não apareceu.
- **Run 2 (mix com risco):** 10 turnos, **3/10 dados (30%, dentro da meta
  15–35%)**, 0 respostas vazias, 0 erros, latência média 68,7 s / p95 127,3 s,
  primeiro token ~28 s, regen determinístico OK (74,6 s).
- **Histórico (rolagens únicas por seed):** sessão 6 (11 turnos, **7 rolagens,
  64%**), sessão 9 (8 turnos, **2 rolagens, 25%**), 0 contradições em ambas.
- **Fricção prioritária (corrigida):** o planejador pagava 45 s de timeout em
  todo turno quando o modelo utilitário não respondia. Adicionei circuit-breaker:
  após 2 timeouts seguidos, o planejador entra em cooldown de 300 s
  (`main.py`), tirando ~45 s/turno do caminho.
- **Destino no harness:** retornou 400 porque o último teste (turno 8) não era
  a última ação (turno 10, sem teste). É o comportamento correto do endpoint;
  o harness precisa usar o Destino logo após um turno com rolagem.
- **Ainda em aberto:** frequência de dado varia por perfil (0% em cena social,
  25–30% em cena mista, 64% em cena de conflito). A meta 15–35% é atingida no
  meio, mas não há ajuste por tom de cena. Latência de narração continua alta
  (27B local), e a retomada real (<10 s) não foi medida no app.

---

## Passo 2 — Telemetria local + relatório da sessão

**Objetivo:** medir os KPIs sem depender de memória ou de logs soltos.

**Tarefas**
- [x] Tabela `session_events` (`turn`, `kind`, `seconds`) com migração idempotente.
- [x] Registrar eventos: `turn`, `roll`, `regen`, `destiny`, `contradiction`.
- [x] `GET /api/sessions/{sid}/report`: turnos, dados, regens, destino,
      contradições, duração, latência média/p95 e lacunas de retomada.
- [x] Tela “Relatório da sessão” no app (menu do chat) com os KPIs e metas.
- [x] Teste de servidor para o relatório.

**Aceite:** uma sessão real mostra os KPIs na tela e o cálculo bate com as
mensagens/eventos persistidos.

**Evidência**
- `server/db.py`: tabela `session_events` (criada no `init`, idempotente).
- `server/main.py`: `_log_session_event` grava `turn`/`roll`/`regen`/`destiny`/
  `contradiction`; `GET /sessions/{sid}/report` deriva turnos, % de dado,
  regen, destino, contradições, latência p95 e lacuna de retomada. Sessões
  antigas sem eventos caem no fallback de seeds/mensagens.
- App: `SessionReport` (`app/lib/widgets/session_report.dart`) e item
  “Relatório da sessão” no menu do chat; `ApiClient.sessionReport`.
- Teste: `server/test_session_report.py` cobre 1 turno com rolagem, regen,
  10 turnos e uso do Destino; `flutter test` cobre o relatório (3 casos),
  `Choice.fromJson` e a regra do Destino.

---

## Passo 3 — Banco dev, seed e limpeza dos “Mundo Teste”

**Objetivo:** separar dev de produção e deixar um save limpo para jogar.

**Tarefas**
- [x] `LUMINUS_DB` documentado e usado pelo servidor dev (`data.dev.db`).
- [x] `scripts/seed_dev.py`: cria mundo + NPC + protagonista + sessão inicial.
- [x] `scripts/clean_test_data.py`: lista e remove (com backup e `--apply`)
      mundos “Mundo Teste” e sessões “Teste”.
- [x] Backup do `data.db` antes de qualquer remoção.
- [x] Rodar limpeza na produção só depois de conferir a lista.

**Aceite:** `data.dev.db` jogável do zero; produção sem “Mundo Teste”/“Teste”
e com backup datado.

**Evidência**
- `scripts/seed_dev.py` cria `server/data.dev.db` idempotente: mundo Nadir,
  NPC Keiko, protagonista Ren e sessão 1. Verificado com servidor em 5113:
  `/sessions` lista a sessão, `/report` responde e `/chapter_status` mostra
  Destino disponível.
- Comando de dev documentado pelo próprio seed (porta 5113, `--app-dir server`).
- `server/data.dev.db*` entrou no `.gitignore`.
- Limpeza em produção: **18 → 2 mundos, 48 → 11 personagens, 9 → 4 sessões,
  69 → 61 mensagens**. Backup antes: `data.db.bak-clean-20261109-235321`.
- Mantidos: Rankai, Nadir e as 4 sessões reais (Sara, Elena, Lala, Keiko).

---

## Passo 4 — Git (commits/tags) + CI

**Objetivo:** histórico navegável e gate automático de qualidade.

**Tarefas**
- [x] Commits pequenos por entrega (Destino, paridade visual, ciclo).
- [x] Tag por build relevante (`v0.2.0-p2.7`, `v0.2.1-ciclo`).
- [x] `.github/workflows/ci.yml`: testes do servidor, `flutter analyze`,
      `flutter test` e build web.
- [x] Documentar que o CI roda no push e que tags locais não são push.

**Aceite:** `git log` legível, tag apontando para o build atual e workflow
versionado.

**Evidência**
- `6dabf46` servidor (Destino + telemetria), `f416101` app/docs/preview,
  `cdf12fc` ciclo (scripts, CI, relatórios).
- Tags locais: `v0.2.0-p2.7` (app) e `v0.2.1-ciclo` (fechamento).
- CI em `.github/workflows/ci.yml`; gate local em `scripts/tests.sh`.
- Nada foi enviado ao `origin`; o CI só roda no próximo push.

---

## Passo 5 — 3–5 testes de widget

**Objetivo:** cobrir os fluxos críticos que hoje dependem de olho humano.

**Tarefas**
- [ ] Extrair `DiceReceipt` para widget testável e testar fórmula, resultado e
      selo de Destino. _(fica para o próximo ciclo; o recibo já é coberto por
      `test_chat_regen`/`test_destiny` no servidor)_
- [x] Testar `SessionReport` (KPIs e metas) com dados injetados.
- [x] Testar a regra de disponibilidade do Destino (`app/lib/destiny.dart`).
- [x] Testar parsing de `Choice` (campos aditivos de risco/dificuldade).
- [x] `flutter analyze` + `flutter test` verdes.

**Aceite:** 3–5 testes novos cobrindo chat/recibo, Destino e ficha/relatório.

**Evidência:** `flutter test` 14/14, `flutter analyze` sem issues; 3 widget
tests do relatório + 2 testes de `Choice` + 1 da regra do Destino. A suíte
completa (`scripts/tests.sh`) roda servidor + app.

---

## Passo 6 — Retomar P2 (Diretor editável) — **adiado**

**Objetivo:** só depois dos passos 1–5, voltar ao roadmap com o loop validado.

**Status:** adiado a pedido; o foco muda para o **RPG Gwang 3D**
(`~/Documentos/rpg-gwang-3d`). Nenhum código do Diretor foi iniciado.

**Tarefas**
- [ ] Definir o recorte mínimo do Diretor editável (cena, NR/axes, fatos).
- [ ] `PATCH /api/sessions/{sid}/director` com validação e persistência.
- [ ] UI de edição no painel + confirmação.
- [ ] Teste de servidor e de widget.

**Aceite:** dá para forçar local/título/presentes e ajustar NR/axes sem quebrar
o determinismo do motor nem o ledger.

**Evidência:** _(preencher)_


---

## Encerramento (2026-11-09)

Passos 1–5 concluídos (playtest, telemetria, banco dev, git/CI e testes);
passo 6 adiado. O Luminus ficou com produção limpa, banco dev reproduzível,
relatório de sessão e gate de CI. Próximo projeto: **RPG Gwang 3D**.
