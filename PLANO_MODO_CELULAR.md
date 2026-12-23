# Modo Celular (servidor local no APK)

Objetivo: jogar o Luminus só com o celular quando o PC não estiver disponível,
usando a API da DeepSeek direto do aparelho, e sincronizar o progresso com o PC
quando ele voltar.

## Decisões fechadas

- **Fallback automático, sem interruptor**: na abertura o app tenta o PC
  primeiro (endereço salvo + UDP). Se o PC não responder, sobe o servidor
  Python local no próprio aparelho e aponta o app para
  `http://127.0.0.1:5111`. Se o PC responder, o app segue no modo PC normal.
- **Motor Python embutido no APK** via `serious_python` (Chaquopy por baixo).
  Reaproveita `server/prompts.py`, `resolution.py`, `aux.py`, `llm.py`, `db.py`,
  `main.py` (mesmas regras, mesmo d20, mesmo SQLite). Nada de reescrever o motor
  em Dart.
- **Pacote móvel enxuto**: sem FastAPI/pydantic/numpy/Pillow. Um shim local
  (`mobile/shim/`) cobre o subconjunto de FastAPI/pydantic usado por `main.py`,
  e `art`/`tts`/`thumbs` viram stubs que respondem "indisponível no modo
  celular". O servidor local usa `http.server` da stdlib na porta `127.0.0.1:5111`
  e expõe o mesmo protocolo HTTP/NDJSON que o app já consome.
- **Voz**: TTS nativo do Android (`flutter_tts`). O endpoint `/api/tts` fica
  desabilitado no modo celular.
- **Imagens**: as imagens existentes (retratos/sprites de personagens, capas de
  história, cenas já geradas) viajam no pacote de sincronização e ficam
  guardadas no celular; o servidor local serve `/art/...` do diretório local.
  Geração nova de imagem/vídeo continua desabilitada no celular.
- **Sincronização PC ↔ celular**: IDs estáveis (`sync_id` UUID) e envio por
  delta. Se a mesma sessão avançou nos dois lados desde o último ponto comum,
  o PC **cria um branch** em vez de sobrescrever. Em modo celular, quando o PC
  volta a responder na rede (verificação periódica), o progresso é enviado ao
  servidor central automaticamente; em modo PC com dados móveis pendentes, o
  envio acontece na abertura em segundo plano.
- **DeepSeek**: chave configurada em Ajustes no aparelho e passada ao Python
  como variável de ambiente. Nunca vai embutida no APK/repositório.

## O que funciona no modo celular

| Recurso | Modo celular |
|---|---|
| Narração (DeepSeek), streaming NDJSON | sim |
| Diretor de cena (planner), resumo, escolhas, consistência | sim (DeepSeek) |
| Motor d20 / ficha / recibo / Destino | sim (mesmo código) |
| Fichas, personagens, histórias, mundos, lugares, elenco | sim (SQLite local) |
| Voz | TTS nativo do Android |
| Imagens já sincronizadas (retratos, capas, cenas) | sim, via `/art` local |
| Gerar imagem/vídeo/retrato/capa, estúdio de arte | não |
| Galeria/estúdio de imagens, Luxile (assistente), KAGESEKAI sync | não |
| RAG/embeddings locais | não (desligado) |

`GET /api/health` no modo celular devolve `"mobile": true` e
`"capabilities": {...}` para o app desabilitar/avisar as telas afetadas.

## Fases

1. **Pacote Python móvel** (`mobile/`, `scripts/stage_mobile_py.sh`): shim
   FastAPI/pydantic + stubs art/tts/thumbs + `mobile_main.py` com servidor HTTP
   local; smoke test local contra uma cópia do `data.dev.db`.
2. **APK**: dependência `serious_python`, empacotar `mobile/` no build
   (`scripts/build_apk.sh`), modo "Celular" em Ajustes (chave DeepSeek, modo,
   status do servidor local), `ApiClient.baseUrl = http://127.0.0.1:5111`.
3. **Voz nativa**: `flutter_tts` na narração automática quando `mobile` e
   botões de arte/vídeo/estúdio desabilitados conforme capabilities.
4. **Sincronização**:
   - migração `_ensure_column` para `sync_id` em sessões/mensagens/personagens;
   - PC → celular: exportar mundo/história/sessão + arquivos de imagem
     referenciados;
   - celular → PC: `POST /api/sync/push` com delta idempotente; conflito =
     novo branch no PC;
   - gatilho pelo UDP discovery já existente + botão manual em Ajustes.
