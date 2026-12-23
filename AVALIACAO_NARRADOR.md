# Avaliação do narrador — 2026-12-14

Fonte analisada: sessão 23 ("O Fio Partido", 9 mensagens, 5 respostas do narrador).

## O que a saída mostrou

**Bom**
- Consequência primeiro: a resposta começa pelo efeito observável da ação do jogador.
- Agência dos NPCs: Cinnamon se coloca entre o jogador e Lumi, calcula saídas.
- Sem onisciência: o narrador não escreve pensamentos nem falas do jogador.

**Problemas**
1. **Repetição de tiques**: "antenas finas" 4x, "engole em seco" 2x, "sorriso que não
   acompanha os olhos" 3x, "o leiloeiro estende a mão" 2x.
2. **Cena estagnada**: 5 respostas e o leilão não fechou; a mesma batida se repete.
3. **Tamanho**: 400–500 palavras por resposta (alvo 150–350).
4. **Anacronismos**: "ventiladores de ventilação", "lâmpadas de Qi", "etiquetas de
   preço flutuando" num império de cultivo.
5. **Números ignorados**: o jogador ofereceu 1 moeda e o leiloeiro aceitou como
   pagamento do lote de 28.
6. **Formato misturado**: aspas numa resposta, travessão em outra.
7. **3 mensagens do jogador sem resposta** (UI permite enviar durante o streaming).

## Causa de raiz encontrada

As regras da história e os beats do capítulo existiam só no JSON da narrativa.
O **planner** (9B, que decide a cena antes do narrador) não recebia nada disso —
só o narrador recebia parte. Por isso a cena virava "Lumi e a moeda" em vez do
leilão de 28 moedas.

## Estudos (arXiv) e o que cada um sugere

- **2612.02922 Remember Me** — grafo de conhecimento como memória de longo prazo
  em pipeline multi-agente melhora persistência de personagem e relações.
  → extrair fatos por turno (entity_facts) e injetar um bloco de relações.
- **2610.38438 RoleFUZZER** — aderência ao papel cai sob pressão do usuário;
  testar com "fuzzing" de mensagens para achar quebras.
- **2511.04962 Too Good to be Bad** — modelos suavizam vilões e manipuladores.
  → instrução explícita de não suavizar NPC ambíguo.
- **2611.01284 Character-Name Concentration** — repetição de nomes e imagens é
  vício mensurável; mitigar por prompt e por inventário do que já foi usado.
- **2601.06039 Operation Veja** — autenticidade vem de Valores, Experiências,
  Julgamentos e Habilidades; cartão de NPC deve trazer valores e julgamentos.
- **2611.30280 Persona consistency** — medir consistência de persona sem
  referência externa (útil para um gate automático).

## Aplicado nesta rodada

- `STYLE_GUIDE` v3: ANTI-LOOP, NÚMEROS E MATÉRIA, tecnologia do mundo,
  consistência de formato, NPC ambíguo não suavizado, figurante sem nome,
  checklist novo.
- 3 fatos de mundo novos (nível tecnológico, preço 28/caixa 42/dívida 90, loja).
- `_story_block()` injetado no **narrador e no planner** (premissa, regras,
  capítulo atual e beats).
- `start` da narrativa define `location` e `scene` da sessão.
- Regra do preço (28) adicionada ao JSON da narrativa e reimportada.

## Re-teste (sessão descartável)

Antes: 1 moeda aceita como pagamento; 443 palavras.
Depois: "A diferença é de vinte e sete"; 282 palavras; cena avança e termina em
escolha.

## Próximos (não feitos)

1. Guarda anti-repetição determinística: n-gramas das últimas 3 respostas no
   prompt como lista "NÃO REPITA".
2. Caixa/dívida no ledger, com validação de transação no planner.
3. Corte duro de tamanho no passe de quality (> 350 palavras).
4. Memória em grafo: extração automática por turno + bloco de relações.
5. Campos VEJA no cartão do NPC.
6. UI: bloquear envio enquanto a resposta está sendo gerada.


## Aplicado na rodada 2 (2026-12-14)

1. **Anti-repeticao deterministica** (`repetition.py`): extrai 3/4-gramas repetidos
   das ultimas 3 respostas e injeta "## NAO REPITA" no narrador e no planner.
2. **Economia no estado**: `story.caixa = 42`, `story.divida = 90` semeados no
   start da historia a partir de `narrative.economy`; `_story_block` injeta
   "ECONOMIA (numeros exatos)" nos dois prompts.
3. **Corte duro de tamanho** (`quality.trim_to_words`, 350 palavras, em fim de
   frase) aplicado no passe de review.
4. **Memoria em grafo** (`knowledge.py`): apos cada turno, o modelo utilitario
   extrai ate 4 fatos `{entity, fact, known_by}` e grava em `entity_facts`
   (dedupe pelo indice unico).
5. **VEJA** no prompt: bloco "AGIR PELO PERSONAGEM (VEJA)" em `build_system`.
6. **UI**: `_sendText`/`_send` bloqueados enquanto `_sending` (fim das mensagens
   seguidas sem resposta).

Testes: `test_repetition_knowledge.py` (8) + suite completa (159 OK).

Teste ao vivo: sessao descartavel, jogador paga 28 moedas -> narrador conta
"uma, duas, tres... ate vinte e oito. Fechado." (348 palavras, cena semeada no
Mercado de Escravos, 3 fatos extraidos para entity_facts).
