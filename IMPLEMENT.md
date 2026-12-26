# IMPLEMENT.md — Modernização do Priston Tale Web

Atualizado em: 2026-12-26
Status: em execução — servidor Python offline/DataServer validado E2E no browser + keepalive estável + E2E automatizado + mundo/inventário/NPCs compartilhados (diálogo, loja comprável/vendável com peso, durabilidade e capacidade de poções, status, quests em cadeia que consomem itens reais e dão itens de recompensa e armazém conectado com conservação de dinheiro) + troca entre jogadores validada com liquidação e rollback de dinheiro/itens + armazém persistente + uso de itens do record/loja + requisitos de equipamento na compra + orquestração local de modelos + sincronização de poção na party + equipamento inválido sem bônus + helper NVIDIA seguro + API NVIDIA validada + vida sincronizada na party + venda vinculada ao item + recompensa de quest com capacidade + peso no crédito da troca + senha offline atômica + nome de personagem validado + quests por nome canônico + serial duplicado recusado + fuzz determinístico de pacotes + campos de 32 bits com wrap + base de mobs (vida/dano/morte) + spawn de mobs no mundo + respawn e pacote de morte + morte/respawn visíveis na vizinhança + mobs perseguem jogadores + pacotes in-game exigem login + progresso de quest persistido + monstros fora do diálogo + identidade estável na loja + crédito de troca com capacidade + crédito preservado no record + armazém exige NPC ativo + alcance máximo do ataque + replay de ataque bloqueado + troca de personagem limpa estado + personagem precisa pertencer à conta + quest de abate + tick periódico do mundo + peso na troca de poções + retorno ao lar dos mobs + catálogo do mundo em JSON + conversor de configurações para JSON + login do git pelo navegador + codec de cubos por dicionário/ordem Z/RLE + editor de spawns no painel + procedência de drops/loja/troca com anticheat consultivo + log de recuperação de itens + restauração de itens + procedência do armazém + dinheiro do armazém conferido + venda auditada + visualizador de auditoria no painel + anticheat de movimento + limites de ataque e pacotes + catálogo por área + descarte de áreas antigas + cache LRU de chunks + deltas persistentes de chunks + quests auditadas + compartilhamento de drops na party + experiência de monstros + rates auditados + cap de dinheiro + progresso de abate no chat + moeda hierárquica + reserva de moeda persistente + comando wallet + ataques de monstros + peso por origem no consumo + efeitos de poção + party + whisper + quests persistentes + codificador de itens/loja + inventário do record + peso/restrições derivados do record + mundo compartilhado/AOI multi-zona/chat + pipeline de assets (PoC) + spawn de monstros/NPCs com coordenadas no mundo — /monster /mymonster /npc_spawn com spawn real + tokenizer de chat com aspas + painel admin do monitor autenticado (login real via loopback) + painel in-game de spawn funcional (digita no chat + clipboard)

## Objetivo

1. **Servidor estável**: substituir gradualmente o `server.exe` (C++/Windows legado) por um servidor Linux moderno, com isolamento de falhas, persistência segura, observabilidade e testes automatizados.
2. **Cliente extremamente leve com streaming**: carregar primeiro apenas o necessário para login/primeiro mapa, buscar assets por chunks sob demanda (interesse do jogador), cache local agressivo e wasm modular.
3. **Testes automatizados desde o início**, parte a parte, com portão de qualidade em CI antes de cada avanço de fase.

## Roadmap de linguagens (2026-12-22)

A ordem é deliberada: primeiro o servidor Python estável e fácil de ler, depois otimizações com gargalo medido.

1. **Fase atual — Python:** manter `server/` como referência de comportamento, cobrindo protocolo, mundo, combate, loja, troca, armazém e quests com testes unitários, fuzz de pacotes e E2E. Critério de saída: suíte verde, E2E estável e código legível (handlers pequenos, domínio separado da sessão).
2. **Rust só com gargalo real:** portar o núcleo de rede (transporte/AOI/serialização) quando profiling mostrar que o `asyncio` é o limite. A fronteira é `GameProtocol.handle_packet` (bytes → respostas), mantendo as regras de jogo em Python até a paridade estar provada.
3. **Erlang/Elixir só para supervisão e escala:** usar BEAM para gateway, supervisão de processos e distribuição entre nós se houver necessidade de cluster; não reescrever a lógica do jogo nele.
4. **Erros e leveza:** vêm de limites de supervisão, backpressure, timeouts, idempotência de pacotes, observabilidade e fuzzing; a linguagem é consequência da medição, não o ponto de partida.

Rust e Erlang ficam, portanto, documentados como próximos passos condicionais: só entram depois do servidor Python estável e legível.

## Otimizações futuras (não implementadas)

### Summon e múltiplos personagens da conta (ideia)

- Um personagem da mesma conta poderia entrar no jogo como *summon* ou segundo personagem controlado, em vez de só um por sessão.
- O limite natural é o número de personagens que a conta pode criar; o record de cada personagem continua separado.
- Envolve outras mecânicas: seleção de personagem ativo, serial/posse por sessão, party entre personagens da mesma conta, compartilhamento de drops/quests, anticheat contra multibox abusivo e sincronização de vida/posição no `WorldHub`.
- Fica só como ideia; nada foi implementado.

### Cache de banda no cliente (IndexedDB)

- O `sw.js` só intercepta HTTP(S); o tráfego do jogo é WebSocket e não passa pelo service worker.
- Cachear no IndexedDB apenas **definições imutáveis** (info de itens, templates de NPC/monstro, metadados de modelo), com chave por versão/hash; TTL só como fallback.
- **Nunca** cachear estado dinâmico (posição, vida, spawn, morte): gera entidade fantasma, dessincronização e superfície de cheat.
- Handshake de versão (cliente envia a versão em cache; servidor responde só o diff) rende mais banda que TTL.
- O `sw.js` atual já faz o correto para assets HTTP: cache por hash de conteúdo.

## Princípios de dados abertos e disponibilidade (2026-12-22)

Vale para este projeto e para todos os projetos da pasta: nada de deixar ninguém desamparado no caminho.

- **Dados visíveis e open source:** formatos documentados, implementação de referência aberta e dados endereçados por hash.
- **Verificação leve:** qualquer dispositivo valida um bloco/chunk com Merkle proof, sem baixar tudo.
- **Participação de baixo custo:** nó pequeno pode guardar uma fração, servir cache ou regenerar a partir do seed; todos recebem por entrega útil.
- **Sem lock-in:** protocolo aberto, deltas do jogador exportáveis e portáveis.
- **Transparência:** ledger público de armazenamento/entrega e regra de recompensa auditável.
- **Privacidade:** o mundo compartilhado é público, mas dados pessoais ficam cifrados; prova pública sem expor conteúdo.
- **Sustentabilidade:** disponibilidade permanente exige taxa de quem demanda, dotação de arquivo e redundância geográfica.

## Estado atual

- Repositório é o site (HTML/JS/wasm + `data/` 3,7 GB) com IIS/`ws.ashx` no Windows.
- Cliente: C++ legado compilado para WebAssembly (`game.js` ~292 KB + `game.wasm` ~6,9 MB), com carregamento sob demanda via `sw.js` e `data_manifest.txt`.
- Servidor: `server.exe` (C++/Visual Studio/ATL/MFC), 32-bit, compartilha fonte com o cliente (`_W_SERVER`).
- Build web: `[project]/src/web/build_web.py`, ajustado para rodar no Linux (emsdk via `$EMSDK`, caminhos, aliases case-insensitive de includes). Último build release no Linux: OK.
- Testes: suíte unittest em `tests/python/` (653 testes verdes em 2026-12-23: 636 do servidor/painel/mundo + 17 do pipeline de assets), cobrindo `server/`, greeting de versão, ponta a ponta WebSocket/persistência, keepalive, painel de monitoramento, mundo/inventário/NPCs, presença compartilhada/chat e pipeline de assets.
- E2E automatizado: `tests/e2e/` com helpers testados por `node --test` e runner Playwright (`run_e2e.js`) cobrindo login, criação, mundo, chat, clã, `POSITION`, autosave, reload e keepalive.
- Start com painel web: `python3 start.py` sobe servidor Python + cliente web local + dashboard em `http://127.0.0.1:8088/` com status visual, métricas, portas, logs ao vivo e controles iniciar/parar/reiniciar.
- Servidor novo: implementação inicial em Python (`server/`) para o subconjunto offline/DataServer; decisão pragmática para validar protocolo e paridade com o legado antes de eventual port em Rust.

## Premissas das estimativas

- Unidade: semanas-dev (1 desenvolvedor sênior em tempo integral).
- Intervalo: otimista / esperado / pessimista.
- Datas assumem início em 2026-12-17 e fim de semana útil; são referência, não compromisso.
- Com 2 devs em paralelo (servidor + cliente/assets): reduzir o esperado para ~55–65% do tempo. Com 3 devs: ~40–50%.
- O cliente C++→wasm é mantido no curto/médio prazo; a reescrita do cliente não está no escopo inicial.

## Cronograma por etapas

| # | Etapa | Escopo resumido | Otimista | Esperado | Pessimista | Marcos |
|---|-------|-----------------|----------|----------|------------|--------|
| 0 | Baseline e infraestrutura de testes | Métricas atuais, telemetria de crash, documentação do protocolo, CI, scaffolds de teste (Python/JS/C++/Rust) | 1 sem | 1,5 sem | 2 sem | CI obrigatório; `pytest`, `node --test`, `cargo test` e harness wasm rodando |
| 1 | Estabilização do legado | Build Linux reprodutível, watchdog/healthcheck, relatórios de crash, fuzzing dos decoders de pacote, correções críticas | 2 sem | 2,5 sem | 3,5 sem | 24h soak sem crash; fuzz sem panics/ASan |
| 2 | Fundação do servidor Rust | Workspace Cargo, gateway WebSocket, codec binário compatível, auth/sessão, rate limit/timeouts, config, supervisor de processos/tarefas | 3 sem | 3,5 sem | 4,5 sem | Login e sessão ponta a ponta com cliente atual; testes de protocolo e integração |
| 3 | Persistência e domínio | Contas, personagens, inventário/equipamento, importação de dados legados, snapshots atômicos, journal, recuperação após queda | 4 sem | 4,5 sem | 5,5 sem | Testes de repositório + domínio + recuperação; paridade com contas existentes |
| 4 | Mundo e protocolo de jogo | Zonas, tick determinístico, AOI/interesse, movimento, spawns, combate/skills, itens, clãs/party/chat | 7 sem | 8 sem | 10 sem | Paridade funcional por módulo; testes determinísticos, golden vectors e soak multi-cliente |
| 5 | Pipeline de assets | Conversão KTX2/WebP/OGG/mesh, dedup, chunks endereçados por hash, manifesto delta, compressão Brotli/zstd | 3 sem | 3,5 sem | 4,5 sem | Conversão determinística; round-trip e integridade por hash testados |
| 6 | Cliente streaming e leve | Shell ES modules, boot mínimo, wasm modular/streaming, scheduler de chunks, prefetch por AOI, OPFS + LRU, Web Workers | 5 sem | 6 sem | 7,5 sem | Orçamento de primeiro carregamento cumprido; smoke Playwright sem erros |
| 7 | Cutover e hardening | Deploy Linux/Caddy/Docker, observabilidade, carga/soak, fault injection, backup/restore, runbooks, rollback | 2,5 sem | 3,5 sem | 4,5 sem | Zero regressões; plano de rollback testado; aposentadoria gradual do `server.exe` |

**Total (1 dev, cenário esperado): ~33 semanas-dev (~7,5 meses).**
- Otimista: ~26 semanas (~6 meses) → conclusão ~jun/2027.
- Esperado: ~33 semanas → conclusão ~ago/2027.
- Pessimista: ~42 semanas (~9,5 meses) → conclusão ~out/2027.
- Com 2 devs (cenário esperado): ~18–22 semanas → ~mai/2027.

Caminho crítico: etapas 2 → 3 → 4 (servidor). Etapas 5 → 6 (cliente streaming) podem ocorrer em paralelo a partir da etapa 2.

## Arquitetura proposta

### Servidor (novo, Linux)
- Implementação inicial: **Python 3 asyncio/stdlib** (`server/`) para o subset offline/DataServer (protocolo binário, contas, personagens, save/load, senhas offline, domínio de jogo). Sem dependências externas; testes com `unittest`.
- **Rust com escopo restrito** (decisão de 2026-12-20): usar somente para negociação de pacotes e gerenciamento de carga/concorrência quando necessário, podendo operar em servidores separados; não migrar o domínio de contas/personagens/mundo para Rust. Reutilizar golden vectors e testes de paridade já produzidos.
- Erlang/Elixir: fora do escopo inicial.
- Possível estrutura Rust (apenas se a carga exigir):
  - `gateway`: WebSocket/TCP, sessão, rate limit, backpressure, timeouts.
  - `protocol`: negociação/codec binário compatível com o cliente atual.
  - `supervisor`: saúde, reinício e distribuição de carga em processos/servidores separados.
- Operação: Linux + systemd/Docker, Caddy/Nginx na borda, Prometheus/OpenTelemetry, logs estruturados, backups automáticos testados.

### Cliente e assets
- Shell leve em ES modules (substitui dependências de página pesadas) com tela de login imediata.
- `game.wasm` em streaming/compilado assincronamente; redução inicial com `-Os`/strip/Brotli e, se necessário, side modules Emscripten por feature.
- Assets convertidos no build para formatos web comprimidos (KTX2/Basis/WebP, OGG/Opus, malhas binárias compactas), deduplicados e divididos em chunks por mapa/tileset/entidade, com nome/hash imutável (CDN-friendly).
- Streaming guiado por interesse: só baixa o que está próximo; prefetch de vizinhos; cancelamento e priorização.
- Cache local: OPFS + Cache Storage com chunks imutáveis, índice por hash, LRU/limite de disco e atualização delta.
- Orçamentos-alvo (banda larga):
  - Shell inicial (HTML/CSS/JS gzip): ≤ 100 KB.
  - Wasm inicial (Brotli): ≤ 2 MB (meta; atual ~6,9 MB bruto).
  - Primeiro mapa jogável: ≤ 5 MB adicionais.
  - Tempo até tela de login: ≤ 3 s.

## Estratégia de testes automatizados

### Ferramentas e CI
- **Python**: `pytest` + `pytest-cov`.
- **JS do site/cliente**: `node --test` (nativo) + `jsdom` quando precisar de DOM + Playwright para smoke/E2E.
- **C++ legado**: harness de teste compilado com `em++`/`compat.h`/`emflags.txt` rodando no Node, ou executável nativo com stubs de `ptwin`; builds ASan/UBSan quando aplicável; `cargo-fuzz`/libFuzzer para decoders.
- **Rust**: `cargo test`, `proptest` (propriedades), `insta` (golden snapshots), `cargo-llvm-cov` (cobertura), `cargo-fuzz`.
- **CI**: GitHub Actions em Linux (principal) + Windows (build legado e `compare_layouts.py`). Caches para emsdk/Cargo. Portões: lint (ruff, clippy, eslint), testes, cobertura mínima e smoke Playwright.

### Metas de qualidade
- Cobertura: ≥ 80% nos módulos novos Python/JS; ≥ 85% nos módulos Rust de protocolo/gateway; ≥ 90% nos módulos críticos do servidor (protocolo, persistência, sessão).
- Fuzz: nenhum panic/crash em corpus de pacotes e dados legados por ≥ 10 min por alvo em CI noturno.
- Soak: ≥ 24 h com múltiplos clientes simulados sem crash, vazamento grave ou corrupção de save.
- Definição de pronto (DoD) de cada parte: código + testes unitários da parte + teste de integração afetado + documentação curta + CI verde.

### Matriz de testes parte a parte

#### A. Ferramentas Python (`[project]/src/web`, `[project]/src/tools`)
| Parte | Testes automatizados |
|---|---|
| `build_web.py` | `case_aliases` (resolução case-insensitive, criação de symlinks, exclusão no `.git/info/exclude` com `[project]` escapado, idempotência), `game_sources`/`ptwin_sources`, `up_to_date` (mtime e dependências `.d`), montagem de flags/inc, `emsdk_env` Linux vs Windows (monkeypatch), geração do `link.rsp` |
| `make_manifest.py` | `file_hash` (conteúdo/conhecido), formato e estabilidade do manifesto, detecção de arquivo alterado/removido/adicionado |
| `make_pack.py` | cabeçalho/índice/hashes determinísticos, empacotar/desempacotar round-trip, arquivo faltante, ordem estável |
| `make_site.py` | `client_files`, `data_web_config` (extensões e headers), cópia com `shutil` mockada, preservação de `config.js` editado |
| `serve.py` | headers COOP/COEP, bloqueio de portas não permitidas, encode/decode de frames WebSocket, proxy/bridge da bridge, servir estáticos e `Range`, log de acesso |
| `check_sources.py` | descoberta de fontes, parsing de saída do compilador, agregação de erros |
| `compare_layouts.py` | parsers `msvc_layouts`/`wasm_layouts` com saídas sintéticas, filtro de structs de pacote, comparação/diff |

#### B. JS do site/cliente (`web/*.js`)
| Parte | Testes automatizados |
|---|---|
| `sw.js` | decisão usar-cache vs rede por hash, matching de URL/escopo, formato do record de hashes, BroadcastChannel de progresso (mock) |
| `fulldl.js` | parsing de `data_manifest.txt`, diff plano vs record, fila/concorrência, cancelamento/retomada, erros HTTP |
| `progress.js` | cálculo de porcentagem/agregação por batch, arredondamento, estados idle/loading/done |
| `display.js` | contas de escala fit/fill/stretch/integer e DPR, limites mínimos, redimensionamento |
| `settings.js` / `admin.js` | defaults, validação, merge de opções, leitura/gravação/legado no `localStorage`, geração de patches de hotuk |
| `perf.js` | formatação de FPS/tempos/memória, cálculo de médias/picos, ordenação de slots |
| `pre.js`, `config.js`, `shell.html` | resolução de URL do servidor, mapeamento de caminhos/patches, modo solo vs compartilhado |
| `sw.js` + `fulldl.js` + `progress.js` | integração com Playwright: primeiro carregamento dentro do orçamento, ausência de erros no console, cache funciona offline |

#### C. C++ legado (harness de testes)
| Parte | Testes automatizados |
|---|---|
| Codec/pacotes de rede | round-trip encode/decode; golden vectors extraídos do servidor atual; `compare_layouts` como teste de CI; fuzz de decoders (sem panic/ASan) |
| `CurseFilter.cpp` | filtro de palavras (maiúsculas/minúsculas, substrings, listas vazias, UTF-8/cp949) |
| `Damage.cpp` | fórmulas de dano/defesa com casos de borda e tabela de casos conhecidos |
| Parsers de config/dados | `hotuk.ini`, `server.ini`, itens/skills/monstros: entradas válidas, inválidas, truncadas |
| `smLib3d`/helpers matemáticos | matriz/vetor, funções geométricas puras |
| `ptwin` filesystem/paths | conversão de caminhos Windows→virtuais no wasm, normalização e limites |
| `ptgfx`/`ptsound`/`ptplatform` | autotestes existentes evoluídos para runner automatizado (headless quando possível) e smoke de inicialização do wasm |

#### D. Servidor Rust (novo)
| Parte | Testes automatizados |
|---|---|
| `protocol` | golden vectors de cada pacote; round-trip; proptest de campos; fuzz de bytes arbitrários sem panic; compatibilidade legado ↔ novo |
| `gateway`/sessão | autenticação (primeiro login cria conta, senha errada), timeouts, rate limit, backpressure, desconexão/reconexão, limite de pacote |
| `domain` (contas/personagens) | criação/validação de nome, níveis/experiência, atributos, save/load, regras de borda |
| `domain` (inventário/itens/trocas) | empilhar/dividir/mover, equipar/requisitos, duplicação concorrente, troca atômica (propriedades) |
| `domain` (clãs/party/chat) | permissões, cargos, convites, saída, limites de configuração |
| `domain` (combate/skills) | fórmulas determinísticas, cooldowns, custos, alcance, casos de borda |
| `world` | tick determinístico com seed; AOI por chunks; spawn/respawn; interesse só envia o que está próximo; ordem de eventos |
| `persistence` | repositórios em SQLite temporário; snapshot atômico; journal; recuperação após crash simulado; importação de `DataServer` legado; backup/restore |
| `supervisor` | falha injetada em zona reinicia sem derrubar o mundo; shutdown gracioso; healthcheck; métricas |
| Integração | cliente de teste conecta, cria personagem, anda, interage, salva, reconecta; múltiplos clientes simulados em soak |

#### E. Pipeline de assets e cliente streaming
| Parte | Testes automatizados |
|---|---|
| Conversores de assets | determinismo (mesma entrada → mesmo hash), preservação de dimensões/metadados, imagens/áudio/malhas de amostra, falhas em arquivo corrompido |
| Chunks/manifesto | geração de chunks por mapa/entidade, nomes por hash imutáveis, deduplicação, manifesto delta, integridade pós-transferência |
| Servidor estático/streaming | suporte a `Range`/prefixos, cache imutável, Brotli/zstd, 404/416, medição de bytes por chunk |
| Scheduler/AOI do cliente | prioridade/prefetch/cancelamento, limites de concorrência, descarte LRU, orçamento de memória |
| Cache OPFS/Cache Storage | mock de OPFS/IndexedDB, reutilização por hash, expiração/limpeza, funcionamento offline |
| Wasm modular | carregamento de side modules sob demanda, fallback quando módulo falta, isolamento de erro |
| E2E navegador | Playwright: login, primeiro mapa, streaming progressivo, orçamento de rede inicial, reload com cache, offline |

## Riscos e mitigações

| Risco | Impacto | Mitigação |
|---|---|---|
| Protocolo binário pouco documentado | Alto | Extrair golden vectors e `compare_layouts` antes de portar; adapter/fachada temporária |
| Diferenças de estado/save legado | Alto | Importador validado por fixtures reais; testes de paridade e rollback |
| Escopo enorme do mundo (mapas/NPCs/skills) | Alto | Migrar por módulos com feature flags; manter `server.exe` atrás do gateway até paridade |
| Crash no cliente wasm legado | Médio | ASan (`--asan`), crash reports, fuzz, correções pontuais; modularização gradual |
| Dados proprietários/formato antigo | Médio | Pipeline reproduzível com testes de round-trip; manter originais no repositório |
| Estimativa com 1 dev | Médio | Reavaliar a cada fase; paralelizar assets/cliente a partir da etapa 2 |

## Estrutura de diretórios proposta

```
tests/
  python/          # pytest dos scripts web/tools
  js/              # node --test + mocks DOM/OPFS
  cpp/             # harness em++/Nano/Node e fixtures
  e2e/             # Playwright
server/            # pacote Python atual (offline/DataServer); workspace Rust futuro em crates/*
assets-pipeline/   # conversores e geradores de chunks (Python/Rust)
```

## Progresso — servidor Python (subset offline/DataServer)

- Pacote `server/` criado sem dependências externas:
  - `protocol.py`: codecs binários compatíveis (`smTRANS_COMMAND`, `smTRANS_CHAR_COMMAND`, `smTRANS_CHAR_COMMAND2`, `TRANS_USERCHAR_INFO`, `TRANS_SERVER_LIST`, `TRANS_RECORD_DATA`/chunks, `PT_EVENTS`, `TRANS_CLAN_WEB`, `TRANS_CLAN_MARK`, `TRANS_PLAYPOS`, `CHATMESSAGE`), constantes/offsets do legado, `get_speed_sum`, `login_safe_key`, `RecordAssembler`, `split_packets`.
  - `passwords.py`: hash offline legado (FNV 64-bit, 20000 rodadas, minúsculas no prefixo+ID) e `OfflinePasswordStore` (`DataServer/password/<id>.pw`); primeiro login cria, seguintes validam; rejeita IDs com caracteres proibidos.
  - `config.py`: parser de `server.ini` (`//` comments, flags, game/clan servers, opções SOD/clã, auto `Clan` para `*CLAN_INGAME`, limite de 8 servidores).
  - `storage.py`: `DataServer` legado (`userinfo/<code>/<id>.dat`, `userdata/<code>/<nome>.dat`, `userdata_backup`, `deleted`, `password`), códigos de nome, nomes reservados `＃` reservados, validação de nomes, criação/exclusão de personagens, restore de backup byte a byte, arquivo `deleted` conforme level (>=20 preserva existente; 10-19 sobrescreve), `CharacterNameList`.
  - `session.py`: máquina de estados `GameProtocol` para login offline/senha, `ID_GETUSERINFO`/`ID_SETUSERINFO`, `PT_EVENTS`, `SERVER_INFO`, `INS/DEL/IS`, `GETRECORDDATA`/`FAILRECORDDATA`, recepção de `RECORDDATA` em chunks, `SaveTime` e `RECORDRESULT`; handlers de jogo (`PLAYERINFO`→`CONNECTED`, `CHECK_NETSTATE*`, `SET_OBJSERIAL`, `POSITION`, `CHATMESSAGE`, `PROCESSINFO`, `PROCESS_TIMEMAX`, `INVEN_POSITION*`, `TRANSPLAYDATA`, `NETWORK_QUALITY`, `CONT_OBJSERIAL`, `CHECK_EXPMONEY`, `SET_BLACKLIST`, `CLAN_WEBREQ`→`CLAN_WEBREPLY`, `CLAN_MARKUP`, `CLAN_UIREQ`→`CLAN_UIREPLY`) com estado de sessão e respostas seguras; `keepalive_packet()` gera `CHECK_NETSTATE` servidor→cliente; clãs respondem estado sem clã (`Code=0`/custos de criação e JSON `clan:null`) e marcas válidas (BMP 32×32 24-bit) ficam armazenadas na sessão.
  - `app.py`/`__main__.py`: servidor TCP asyncio (`PristonServer`) com limite de usuários, fechamento em pacote inválido, integração com `GameStorage`/`OfflinePasswordStore`, bridge WebSocket embutida (`bridge_port`, `is_bridge_serving`, `bridge_bound_port`) e CLI (`python -m server`, flags `--ws-port`/`--no-ws-bridge`; padrão da bridge = porta do jogo + 10); envia heartbeat `CHECK_NETSTATE` a cada 2 s enquanto `protocol.state.in_world`, com escrita protegida por lock e task encerrada no fim da sessão.
  - `wsbridge.py`: bridge WebSocket→TCP compatível com o legado (`127.0.0.1:10017`), handshake RFC 6455 (inclui GUID correto), framing com máscara/continuacão/ping/pong/close, limite de frame 16 MB, timeout de conexão e close 1011 quando o servidor de jogo não está disponível.
- Compatibilidade web: porta TCP 10007 e bridge WebSocket em `127.0.0.1:10017` (`port+10`), como no `ptwsbridge.cpp`; a bridge em `[project]/src/web/serve.py` teve o GUID do handshake corrigido (`258EAFA5-E914-47DA-95CA-C5AB0DC85B11`) e a leitura de frames passou a ser exata (loop de leitura).
- Validação web do login corrigida: o cliente ficava em `"Establishing Connection...."` porque `HoOpening::FrameMain` exige `GameErrorValue == 0` e `CheckServerInfo` só zera via `SetGameError(0)` ao receber `smTRANSCODE_VERSION`. O servidor passou a enviar `SM_TRANSCODE_VERSION` (`SERVER_LIMIT_VERSION=167`) imediatamente após aceitar o TCP; `pack_version_packet` e testes de greeting foram adicionados.
- Testes: `tests/python/test_server_{protocol,config,passwords,storage,session,app,wsbridge}.py` + pipeline — 178 testes verdes com `python3 -m unittest discover -s tests/python -q`; mais 375 testes de mundo/inventário/NPCs/clãs/spawner/catalog, totalizando 653 testes verdes; `python3 -m compileall -q server tests/python` OK.
- Próximos passos: evoluir para os módulos de jogo (mundo, combate, inventário, NPCs, clãs) e decidir Rust apenas para gargalos medidos.

## Progresso — mapeamento e catálogo de campos (2026-12-24)

- ``server/field_map.py``: mapeamento ``FieldCode↔nome de mapa`` (ordem de ``field.cpp``), com ``FIELD_NAMES`` contendo 94 entradas validadas contra o ``field.cpp`` real. Funções `field_area`, `field_name`, `field_files` e `read_field_names` para resolução de códigos, nomes e arquivos ``.spc/.spm/.spp`` por área. Testes em `tests/python/test_field_map.py` (5 testes) e `tests/python/test_field_catalog.py` cobrem tabela, áreas conhecidas, caminhos, nomenclatura e arquivos por área.

- ``server/field_catalog.py``: `placed_definitions` e `load_field_npcs` convertem ``.spc`` + scripts ``.npc`` em `NpcDefinition` com posição/ângulo/área absolutos. Resolução case-insensitive de caminhos de script. Suporte a scripts legados com pastas de caixa variada.

- ``server/world.py``: `NpcDefinition` ganhou campo `angle`, `WorldState.ensure_catalog` passa `angle` e `area` ao spawn. `WorldSpawner` com tick determinístico, intervalos mínimos/máximos, limite simultâneo, sistema de lote e raio de 256–4096 ao redor do jogador.

- ``server/field_monsters.py``: resolução ``.spm`` + ``Monster/*.inf``, sorteio/distribuição `MonsterCatalog.choose/counts`, `to_spawner()` para conversão para o WorldSpawner. Catálogo real com 1181 definições de monstras.

- ``server/__main__.py``: novo CLI `--area <código|nome>` que resolve `GameServer/Field/<map>.spc/.spm` via `field_map`, define `--field/--spawn-field` quando ausentes, exige `--game-server/--field`. Instala catálogo e spawner no servidor.

- Testes: `tests/python/test_field_map.py` (5 testes verdes), `tests/python/test_field_catalog.py` (12 testes verdes incluindo `test_real_village`, `test_placed_definitions_use_absolute_positions`, `test_area_and_forget`, etc.), `tests/python/test_server_spawner.py` (12 testes verdes cobrindo `area_and_forget`, `batch_and_positions`, `choose_is_weighted_and_deterministic`, `tick_respects_interval_and_limit`, `tick_without_players_or_spawner`, `validation`). Suíte completa: 653 testes Python + 6 Node verdes, `git diff --check` OK.

## Progresso — validação E2E no browser (2026-12-18)

- Stack local validada com o cliente wasm real: `serve.py` em `127.0.0.1:8099` (`/ws.ashx`) → TCP `127.0.0.1:10007` (`python3 -m server`, bridge em `10017`), dados em `/tmp/opencode/pt_data`.
- Fluxo completo validado via Chrome headless + Playwright/CDP (viewport 1100×707, canvas 800×600 escalado; cliques mapeados por `getBoundingClientRect`):
  1. Login criptografado `player`/`secret` → `ID_GETUSERINFO`/`ID_SETUSERINFO` → tela `"Select Server"` (`WebPT` clicado em game `(390,423)`).
  2. Conta sem personagens → `Create Character` (`(400,180)`) → `Tempscron` (`(325,185)`) → `Pikeman` (`(318,430)`) → terceira face (`(528,486)`) → nome `"Tester"` → diálogo `"Creation completed. Confirm?"` confirmado em `(327,456)` (botão `Yes`; `HoMessageBox` em `(250,400)` com botões 64×32 em `x=295..359`/`369..433`, `y=440..472`).
  3. `INSRECORDDATA` (92 bytes) → eco `84` bytes `WParam=1` → carregamento do mapa → `GETRECORDDATA` (`52` bytes) → `FAILRECORDDATA` esperado para placeholder zerado → criação local do personagem → entrada em Ricarten Town → autosave `RECORD_DATA` (1816 bytes) → `RECORDRESULT` (`WParam=1`) e gravação de `userdata/215/Tester.dat` (16384 bytes; backup do placeholder em `userdata_backup/215/Tester.dat`), `userinfo/205/player.dat` com `Tester`, `SaveTime` atualizado.
  4. Reload completo do cliente: login → `Select Char` lista `Tester` (Level 1, Tempskron, Pikeman) → clique no personagem + `Confirm` → diálogo `"Continue this tale?"` (`Yes`) → `GETRECORDDATA` retorna `RECORDDATA` (1808 bytes) a partir do save → entrada em Ricarten Town com o record persistido.
- Record salvo verificado com `parse_record_header`: `name='Tester'`, `job_code=4`, `level=1`, `model_name='char\\tmABCD\\c001.ini'`, `model_name2='char\\tmABCD\\tmh-c03.inf'`, `start_field=3`, `save_time` atualizado pelo servidor.
- Pacotes de jogo: o cliente passou a receber respostas `CONNECTED` e `CHECK_NETSTATE`; com isso revelou e o servidor passou a tratar sem quebrar o fluxo: `TRANSPLAYDATA` (`0x48470013`, 84/148/284 bytes = 44 + N×40 + extensões, estado de posição/ângulo), `NETWORK_QUALITY` (`0x484700E0`), `CONT_OBJSERIAL` (`0x48478010`), `CHECK_EXPMONEY` (`0x50320010`, 44 bytes), `PROCESSINFO`, `PROCESS_TIMEMAX`, `INVEN_POSITION*` (332 bytes), `CHECK_NETSTATE2..5` (eco de keepalive), `SET_OBJSERIAL` (`0x4847008D`, atualiza o serial da sessão) e `SET_BLACKLIST` (`0x48470033`, apenas log/alerta, sem desconectar). `CLAN_WEBREQ` (`0x50320C20`) e `CLAN_UIREQ` (`0x50320C23`) agora respondem em partes `CLAN_WEBREPLY`/`CLAN_UIREPLY` com estado sem clã (`isClanMember` com `Code=0`, custos e regras; `bmp` vazio; JSON `clan:null`), removendo o timeout de 15s do cliente (revalidado no browser em 2026-12-20: painel abriu com “No clan”/“You are not in a clan.” sem timeout). `CLAN_MARKUP` (`0x50320C22`) valida `TRANS_CLAN_MARK` e o BMP 32×32 24-bit antes de armazenar a marca na sessão; os novos codecs/handlers (`TRANS_CLAN_MARK`, keepalives extras e `SET_OBJSERIAL`) têm testes unitários de protocolo e sessão. Também foram adicionados `POSITION` (`0x48471002`, `TRANS_PLAYPOS` 28 bytes: área/posição/vida, com validação de vida) e `CHATMESSAGE` (`0x48471001`, pacote variável com mensagem limitada a 255 bytes, armazenada no estado sem logar conteúdo).
- Harness CDP persistente em `/tmp/opencode/` (`cdp_setup.js`, `cdp_click.js`, `cdp_shot.js`, `cdp_type.js`, `cdp_relogin.js`, logs e screenshots), com Chrome remoto em `127.0.0.1:9222`.
- Próximos passos: transformar o roteiro E2E em teste automatizado reproduzível, ampliar o domínio de mundo/inventário/NPCs/clãs sobre os pacotes de jogo observados e manter o E2E validando cada novo handler.

## Progresso — correção do ciclo de reconexão (2026-12-20)

- **Causa raiz:** `TransCheckNetwork` (`[project]/src/netplay.cpp`) roda a cada 512 ticks de `PlayCounter` (~7,0–7,1 s no browser), igual ou acima de `RECONNECT_LIMIT_TIME = 7*1000`. `dwMainServ_RecvTime` só é renovado quando chega pacote servidor→cliente; após o login o servidor Python não enviava nada, disparando `Reconnect Server(Main)` a cada ~7 s.
- **Correção:** `PristonServer` envia heartbeat `CHECK_NETSTATE` (`0x4847008b`, 24 bytes, `sparam=server_time_ms`, `LParam/WParam/EParam=0`) a cada 2 s enquanto `protocol.state.in_world`, com task encerrada no fim da sessão e escrita protegida por lock; `GameProtocol.keepalive_packet()` gera o pacote.
- **Testes:** cobertura em `tests/python/test_server_app.py` (heartbeat assíncrono) e `tests/python/test_server_session.py` (`keepalive_packet`); suíte completa com 178 testes verdes e `python3 -m compileall -q server tests/python` OK.
- **E2E real no browser (Chrome/CDP + Playwright, `pt-settings` em `800x600`):**
  - Login `player`/`secret`, criação de `Tester` (Pikeman), entrada em Ricarten, chat `CHATMESSAGE` (`0x48471001`, 36 bytes) e `POSITION` sintético (`0x48471002`, 28 bytes: área `0x21`, x=1234, y=5678, z=90, vida 190/210) validados.
  - Log do servidor: 87 heartbeats `send heartbeat size=24 code=0x4847008b` (~2 s), 23 `CHECK_NETSTATE` recebidos do cliente, sessão estável >30 s sem `Reconnect Server(Main)`/`Connection lost with Server`.
  - Clã validado: botão `Clan` abriu painel com “No clan”/“You are not in a clan.”; `CLAN_WEBREQ`/`CLAN_WEBREPLY` e `CLAN_UIREQ` responderam sem timeout.
  - Save/load: autosaves `RECORDDATA`/`RECORDRESULT` geraram `userdata/215/Tester.dat` (16384 bytes), `userdata_backup/215/Tester.dat`, `userinfo/205/player.dat` e `password/player.pw`; `parse_record_header` confirmou `Tester`, `job_code=4`, `level=1`, `start_field=3`, `save_time` atualizado.
  - Reload completo: login → `Select Char` → `Confirm` → “Continue this tale?” → `GETRECORDDATA`/`RECORDDATA` (1808 bytes) → entrada no mundo, com heartbeats contínuos.
  - `VERSION` (`0x4847008a`) apareceu exatamente 3 vezes no log (login inicial, bridge sintético de `POSITION` e reload), uma por conexão, sem reconexões repetidas; screenshots em `/tmp/opencode/final_*.png` e `/tmp/opencode/reload_*.png`.
- **Próximos passos:** ampliar o domínio de mundo/inventário/NPCs/clãs sobre os pacotes de jogo observados, mantendo o E2E automatizado validando cada novo handler.

## Progresso — E2E automatizado (2026-12-20)

- **Runner:** `tests/e2e/run_e2e.js` sobe servidor Python e `serve.py` em portas livres, prepara site temporário (`tests/e2e/lib.js`), lança Chromium via Playwright e executa o roteiro completo com limpeza de processos no `finally`.
- **Helpers e testes:** `tests/e2e/lib.js` (`prepareSite`, `encodePositionPacket`, `gamePoint`, `parseCliArgs`, `makeTempWorkspace`) cobertos por `tests/e2e/lib.test.js` com `node --test` (4 testes verdes); `encodePositionPacket` corrigido para o layout real de `TRANS_PLAYPOS` (`<iiIiii2h`, 28 bytes, `life`/`lifeMax` em `int16` nos offsets 24/26).
- **Comando:** `NODE_PATH=/home/sv/projetos/node_modules node tests/e2e/run_e2e.js`.
- **Opções:** `--keep` mantém workspace/artefatos, `--artifacts DIR` fixa o diretório, `--headed` abre o browser, `--boot-wait-ms N` e `--stability-ms N` ajustam tempos, `--stage-screenshots` salva capturas por etapa.
- **Ajustes de interação validados:** cliques no canvas usam `mouse.move` + `mouse.down` + espera de 150 ms + `mouse.up` (o WASM/SDL lê o estado do mouse por frame); após `Create Character` é necessário aguardar ~8 s para a animação/seleção de tribo (`RaceMarkBlendCount >= 200`).
- **Cobertura E2E:** login `player`/`secret`, criação de `Tester` (Tempscron/Pikeman), arquivos persistidos, 10 s de estabilidade + heartbeats, chat `hello heartbeat fix`, painel de clã sem timeout, `POSITION` sintético via WebSocket bridge, reload/`Select Char`, segundo período estável e validação final de `#log`/console sem `Reconnect Server(Main)`/`Connection lost with Server`/`pageerror`.
- **Asserções:** `VERSION` (`0x4847008a`) exatamente 3 vezes (login, bridge, reload); `userdata/215/Tester.dat` 16384 bytes; `userdata_backup/215/Tester.dat` inicialmente 24576 bytes (placeholder `SR_RECORD_MEMORY_SIZE`; após saves seguintes 16384); `userinfo/205/player.dat` 240 bytes; `password/player.pw` 16 bytes; sem `Traceback`/`closing client` no log do servidor.
- **Resultado:** execução completa `--keep --stage-screenshots` passou em ~5 min (16:37:20–16:42:30), com artefatos em `/tmp/pt-e2e-EB8rDx` (workspace limpo automaticamente sem `--keep`).
- **Próximos passos:** integrar o runner ao CI e ampliar o domínio de mundo/inventário/NPCs/clãs sobre os pacotes de jogo observados, mantendo o E2E automatizado validando cada novo handler.

## Progresso — script de start e painel web de monitoramento (2026-12-20)

- **Comando:** `python3 start.py` (também executável via `./start.py`); sobe `python -m server` e `[project]/src/web/serve.py`, abre o painel em `http://127.0.0.1:8088/` e encerra tudo com Ctrl+C/SIGTERM.
- **Arquivos:** `start.py` (entrada), `server/monitor.py` (gerenciamento de processos, portas, métricas, API HTTP e CLI), `server/monitor_ui.py` (dashboard HTML/CSS/JS embutido, sem CDN/dependências externas).
- **Painel visual:** cartões por processo com status, PID, uptime, CPU, RAM e estado de cada porta (10007/10017 no servidor e 8080 no site); indicador geral (`Operacional`/`Parcial`/`Parado`); gráfico de CPU/memória do host; logs ao vivo com filtro por origem, busca, pausa e limpeza; botões por processo e globais (`Iniciar tudo`, `Reiniciar tudo`, `Parar tudo`) e link `Abrir jogo`.
- **API:** `GET /api/status`, `GET /api/logs?after=&limit=&source=`, `GET /api/health`, `POST /api/action` (`start|stop|restart` com `target`, `start_all|stop_all|restart_all`); CSP restritiva, sem CORS, validação de JSON/origem e vínculo padrão em `127.0.0.1` (controles sem autenticação; não expor em redes não confiáveis).
- **Opções:** `--no-browser`, `--host`, `--monitor-port`, `--site-port`, `--game-port`, `--bridge-port`, `--config`, `--data-root`, `--name-list`, `--python`, `--log-level`, `--max-log-lines`; conflitos de porta são detectados antes de iniciar.
- **Testes:** `tests/python/test_server_monitor.py` adiciona 17 testes cobrindo classificação/buffer de logs, métricas e parsers, portas, ciclo de vida/erros/timeout de processos, ações do manager, API/segurança HTTP, CLI/especificações, rejeição de porta ocupada e integração real de `start.py` com stop/start/SIGTERM; suíte completa com 211 testes verdes, `compileall` OK e 5 testes Node verdes (4 helpers + 1 smoke visual).
- **Smoke visual automatizado:** `tests/e2e/monitor.test.js` sobe o `start.py` com portas temporárias, abre o dashboard no Chromium/Playwright, valida os 2 cartões, estado `Operacional`, link do jogo, logs renderizados, ciclos `Parar tudo`/`Iniciar tudo`, screenshot renderizado e ausência de erros de console; encerra processos e workspace temporário ao final. Comando: `NODE_PATH=/home/sv/projetos/node_modules node --test tests/e2e/*.test.js`.
- **Próximos passos:** usar o painel no fluxo diário local e, se necessário, adicionar autenticação/HTTPS antes de qualquer exposição remota; manter o E2E e os testes do painel no CI.

## Progresso — mundo, inventário e NPCs (2026-12-20)

- **Mundo/NPCs (`server/world.py`):** `WorldState` com instâncias de NPC, alocação de serial único (`0x70000000+`), busca por serial, proximidade por distância, catálogo idempotente com offsets e limpeza por sessão. Catálogo inicial: `Guard` (`char\npc\MN-001`), `Buma` (`char\monster\Buma`) e `Derik` (`char\npc\Derik`).
- **Protocolo de mundo:** constantes para `GETPLAYERINFO` (`0x48470021`), `PLAYDATAGROUP` (`0x48470014`) e `PLAYDATA1` (`0x48470010`); empacotadores de `smTRNAS_PLAYERINFO` (504 bytes) e grupo de movimento `smPLAYDATA` (40 bytes por entrada + header/trailer), mantendo o layout legado.
- **Fluxo no cliente:** ao receber `PLAYERINFO` do jogador, o servidor responde `CONNECTED` e anuncia os NPCs via `PLAYDATAGROUP`; o cliente cria os objetos e pede `GETPLAYERINFO`, respondido com a info completa do NPC. O cliente real pediu as 3 infos e baixou `MN-001`, `Buma` e `Derik` (`.inx`, `.smb`, `.smd`, texturas).
- **Inventário (`server/inventory.py`):** `InventoryState` acompanha as listas de itens equipados (`INVEN_POSITION`) e temporários (`INVEN_POSITION2`), com posição normalizada, detecção de duplicatas, remoção/substituição por diff, revisão, contagem, resumo por categoria e separação equipado/temp. Categorias cobrem armas, armaduras, acessórios, poções, dinheiro, quest, evento, craft e receita.
- **Sessão:** `SessionState` mantém mundo e inventário por conexão, limpa ambos no reset; `GETPLAYERINFO` é despachado; `INVEN_POSITION*` alimenta o domínio e registra duplicatas.
- **Testes:** `tests/python/test_server_world_inventory.py` cobre serialização, offsets, projeção, pacotes de mundo, categorias, diff de inventário, sessão e reset (10 testes novos). Suíte completa: **211 testes verdes** + `compileall`; E2E completo passou com `NPC world spawn verified (3 info requests)` e artefatos em `/tmp/pt-e2e-fkSYYS`.
- **Próximos passos:** ampliar NPCs para interação (diálogo, loja, quest), validar requisitos/equipamento e uso de itens; AOI por área/distância foi implementado nas seções seguintes.

## Progresso — mundo compartilhado e chat entre sessões (2026-12-20)

- **`server/world_hub.py`:** registro thread-safe de jogadores por serial, troca de presença entre sessões (`PLAYDATA` groups com serial/posição/ângulo), resposta de `GETPLAYERINFO` a partir do hub e broadcast de chat com o nome do remetente. Cada jogador tem outbox própria; `drain()` entrega os pacotes pendentes.
- **Integração no servidor (`server/app.py`):** `PristonServer` cria um `WorldHub` compartilhado, injeta no `GameProtocol`, mapeia serial → writer/lock e drena as outboxes para todas as sessões. Desconexão remove o jogador do hub; o lock por conexão serializa respostas, heartbeats e broadcasts.
- **Integração na sessão (`server/session.py`):** `PLAYERINFO` registra o jogador; `GETPLAYERINFO` consulta NPC local e depois o hub; `POSITION`/`TRANSPLAYDATA` atualizam a posição no hub; `CHATMESSAGE` retransmite para os demais; novo login remove a sessão anterior da mesma conexão.
- **Pacotes:** `pack_player_info`, `pack_play_data_raw`, `pack_play_data_entries` e `pack_server_chat_message` (header de 12 bytes para chat geral, compatível com `pData->Buff[3*4]` do cliente).
- **Testes:** `tests/python/test_server_world_hub.py` cobre presença, info, posição, chat, validação, unregister/clear e um teste assíncrono com dois clientes reais no `PristonServer` (um vê o outro, recebe `GETPLAYERINFO` e o chat). Suíte completa: **211 testes verdes**.
- **E2E:** passou novamente com o fluxo completo do cliente (`--keep --stage-screenshots`), incluindo spawn de 3 NPCs e reload; artefatos em `/tmp/pt-e2e-jalqzy`. Os tempos de criação foram reforçados (12 s após Create Character e clique duplo em Tempscron) para reduzir flakes de input.
- **Próximos passos:** interação de NPC (diálogo/loja/quest), requisitos de itens e refinamento do AOI.

## Progresso — AOI, uso de item e fala de NPC (2026-12-20)

- **AOI no mundo compartilhado (`server/world_hub.py`):** visibilidade por distância ao quadrado (`DEFAULT_VIEW_DISTANCE_SQ = 0x200000`) e área (`POSITION_SHIFT = 8`, `FLOATNS` do cliente web), com conjuntos `visible` por jogador. Ao entrar no alcance, ambos recebem o `PLAYDATA` um do outro; ao se mover, só os visíveis recebem atualização; ao sair, a visibilidade é removida e o cliente elimina o jogador distante pelo próprio timeout/distância. Chat comum também respeita o alcance.
- **Uso de item (`server/inventory.py` + `server/session.py`):** `InventoryState.consume(code)` remove a primeira ocorrência (equipado antes de temporário), incrementa a revisão e retorna o item; o handler `USEITEM_CODE` (`0x4847005B`) registra o comando, consome quando possível e expõe `used_item`/`consumed_item_code` na sessão.
- **Interação de NPC (`server/world.py` + `server/session.py`):** ao receber `GETPLAYERINFO` de um NPC ainda não cumprimentado, o servidor responde a info completa e envia `WHISPERMESSAGE` (`0x48471005`, 16-byte header) com “Hello, traveler.”; o cumprimento é enviado uma vez por NPC/sessão.
- **E2E:** coordenadas de login corrigidas pelas posições reais do `HoOpening.cpp` (conta em `y=380`, senha em `y=430`, botão em `(332,488)`), eliminando o caso em que a senha era digitada no campo de conta. Criação reforçada (12 s + clique duplo em Tempscron). Execução final passou integralmente com spawn de 3 NPCs, chat, clã, POSITION, reload e keepalive; artefatos em `/tmp/pt-e2e-3TjGbw`.
- **Validação:** 211 testes Python verdes, 5 testes Node verdes, `compileall` e `git diff --check` OK.
- **Próximos passos:** menus/interação de NPC (loja, quest, diálogo), validação de requisitos de equipamento, efeitos reais de itens e AOI multi-zona refinado.

## Progresso — slots de equipamento, atributos e despawn AOI (2026-12-20)

- **Slots (`server/inventory.py`):** mapeamento dos 16 `ItemPosition` do cliente (`right_hand`, `left_hand`, `armor`, `amulet`, `right_ring`, `left_ring`, `sheltom`, `armlet`, `gloves`, `boots`, `potion_1..3`, `costume`, `premium_ring_1/2`), com `slot_name`, `slot_layout`, flag temporária `0x100` e validação de posições desconhecidas ou equipamento em slot de poção.
- **Atributos:** `InventoryItem.stats` lê os índices de `Performance` enviados pelo cliente (`damage`, `defence`, `block`, `absorb`, `attack_rating`); `InventoryState.stats` agrega o equipamento efetivo e `effective_equipped` evita contar duas vezes a arma de duas mãos, que o cliente replica nos slots 1 e 2.
- **Despawn AOI (`server/world_hub.py`):** quando dois jogadores saem do alcance (distância ou troca de área) ou um se desconecta, o hub envia a cada cliente sobrevivente uma atualização `PLAYDATA` com posição deslocada além de `DIST_TRANSLEVEL_DISCONNECT` (`0x320000`) antes de remover a visibilidade mútua, evitando “fantasmas” no cliente.
- **Sessão:** o log de `INVEN_POSITION*` agora inclui atributos agregados e avisa sobre problemas de slot.
- **Testes:** 3 testes novos (2 de inventário e 1 de AOI) em `tests/python/`; suíte completa com **214 testes verdes**, 5 testes Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** execução completa passou com spawn de 3 NPCs, chat, clã, POSITION, reload e keepalive; artefatos em `/tmp/pt-e2e-PLyrsh`.
- **Próximos passos:** menus/interação de NPC (loja, quest, diálogo), requisitos de equipamento e efeitos reais de itens.

## Progresso — AOI multi-zona com índice espacial (2026-12-20)

- **Índice por área/chunk (`server/world_hub.py`):** cada jogador é indexado em uma célula `(área, x // chunk, z // chunk)`; `chunk_size = isqrt(distância_de_visão) << POSITION_SHIFT` (370.688 unidades no padrão). A sincronização consulta apenas a célula atual, as 8 vizinhas e os jogadores já visíveis, preservando a verificação exata de distância/área.
- **Reindexação:** registro, movimento e troca de área atualizam a célula; jogadores com área `0` continuam funcionando como “curinga” e são incluídos explicitamente. Chat usa os mesmos candidatos.
- **Debug:** `WorldHub.chunk_size` expõe o tamanho da célula e `players()` inclui o chunk atual de cada jogador.
- **Testes:** 2 testes novos cobrem reindexação em movimento/troca de área e visibilidade de área `0` entre áreas; suíte completa com **216 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** execução completa passou com spawn de 3 NPCs, chat, clã, POSITION, reload e keepalive; artefatos em `/tmp/pt-e2e-esDwfh`.
- **Próximos passos:** menus/interação de NPC (loja, quest, diálogo), requisitos de equipamento e efeitos reais de itens.

## Progresso — diálogo de NPC por chat (2026-12-20)

- **`server/dialogue.py`:** `NpcDialogue` mantém o NPC ativo por sessão, com alcance `TALK_RADIUS = 4096`. Comandos `npc`, `talk` ou `menu` abrem o menu; é possível escolher o NPC mais próximo ou filtrar por nome/serial (`npc Guard`, `npc 0x70000000`).
- **Menu:** `[1] Greeting  [2] Rumors  [3] Quest  [0] Close`; opções respondem por `WHISPERMESSAGE` do NPC, com saudações específicas para `Guard`, `Buma` e `Derik`, rumores determinísticos por serial e aviso de que ainda não há quests.
- **Sessão (`server/session.py`):** o estado de diálogo é limpo no `reset`; mensagens de chat que não são comandos nem opções continuam fluindo como chat normal. O menu fecha se o jogador se afastar do NPC.
- **Testes:** `tests/python/test_server_dialogue.py` adiciona 5 testes (seleção, opções, nome/serial, distância e integração com `GameProtocol`); suíte completa com **221 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** execução completa passou com chat, clã, POSITION, reload e keepalive; artefatos em `/tmp/pt-e2e-Qx6Itw`.
- **Próximos passos:** menus reais de loja/quest do NPC, requisitos de equipamento e efeitos reais de itens.

## Progresso — requisitos de equipamento (2026-12-20)

- **`server/item_requirements.py`:** converte o código numérico do item para o nome legado (`WA101`, `OR211`, `OS101` etc.) usando as famílias de `sinItem.h`, lê o `OpenItem/<código>.txt` em CP949 e extrai nível, força, espírito, talento, destreza e saúde.
- **Validação:** nível do personagem contra `*레벨`; classe de arma conforme `CanClassUseWeapon` (daggers só Assassin, phantoms só Shaman, vambraces só Martial Artist e Martial Artist não usa outras armas).
- **Atributos:** `RecordHeader` agora expõe força, espírito, talento, destreza e saúde (offsets 188–204 do `smCHAR_INFO`); a sessão guarda esses valores e valida também `*힘`, `*정신력`, `*재능`, `*민첩성` e `*건강`. `build_record` aceita os atributos para testes.
- **Sessão (`server/session.py`):** o record carregado/salvo atualiza `character_level`/`character_job`/`character_stats`; cada `INVEN_POSITION` equipado recalcula `equipment_issues` e registra avisos no log.
- **Testes:** `tests/python/test_server_item_requirements.py` adiciona 4 testes (nomes de código, parsing real de `OR211`/`DA118`, nível/classe/atributos e integração com sessão) e `test_server_protocol.py` valida os atributos do record; suíte completa com **226 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** execução completa passou com spawn de 3 NPCs, chat, clã, POSITION, reload e keepalive; artefatos em `/tmp/pt-e2e-Cs5Ad2`.
- **Próximos passos:** efeitos reais de itens e menus de loja/quest do NPC.

## Progresso — efeitos reais de poções (2026-12-20)

- **Catálogo (`server/item_requirements.py`):** além dos requisitos, lê `*생명력상승`, `*기력상승` e `*근력상승` do `OpenItem` e expõe `life_restore`, `mana_restore` e `stamina_restore`.
- **Categorias (`server/inventory.py`):** todas as famílias `0x04xxxxxx` (mana, vida e stamina) são classificadas como `potion`.
- **Sessão (`server/session.py`):** ao consumir uma poção, envia `PARTY_POTION` (`0x484700D0`) com vida/mana/stamina; o cliente já trata esse comando em `LaunchPartyPostion` e aplica os efeitos. A vida do servidor é limitada por `life_max`.
- **Testes:** 2 testes novos cobrem a leitura dos efeitos de `PL101`/`PM101`/`PS101` e o envio de `PARTY_POTION` com atualização de vida; suíte completa com **228 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado nesta fatia porque o roteiro atual não usa itens; o último E2E aprovado segue em `/tmp/pt-e2e-Cs5Ad2`.
- **Próximos passos:** menus de loja/quest do NPC e ampliar efeitos/itens especiais.

## Progresso — listagem de loja no diálogo de NPC (2026-12-20)

- **Catálogo:** `ItemRequirement` agora lê também `*가격`; `NpcDefinition.shop_items` define os itens vendidos por `Guard`, `Buma` e `Derik`.
- **Diálogo (`server/dialogue.py`):** o menu passa a ter `[4] Shop`; a opção lista nome e preço reais do `OpenItem` para cada item do NPC, ou “I have nothing to sell.” quando não há catálogo.
- **Sessão:** o catálogo de itens é passado ao diálogo, então as respostas saem por `WHISPERMESSAGE` como as demais opções.
- **Limite atual:** é listagem; compra/venda ainda exige serializar o `sITEMINFO` completo que o cliente espera em `SHOPTITEM`.
- **Testes:** 1 teste novo de diálogo/loja e preço no catálogo; suíte completa com **229 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado nesta fatia porque o roteiro atual não abre a loja; o último E2E aprovado segue em `/tmp/pt-e2e-Cs5Ad2`.
- **Próximos passos:** transação de compra/venda, quests de NPC e mais efeitos de itens.

## Progresso — vitais, status no diálogo e poções completas (2026-12-20)

- **Record (`server/protocol.py`):** `RecordHeader` agora lê vida, mana e stamina (atual/máximo) do `smCHAR_INFO`; `build_record` aceita esses valores.
- **Sessão (`server/session.py`):** guarda HP/MP/SP máximos e atuais, dinheiro do personagem e aplica poções com clamp nos três vitais; `PARTY_POTION` leva somente a recuperação efetiva.
- **Diálogo (`server/dialogue.py`):** nova opção `[5] Status` mostra nível, classe, HP/MP/SP, ouro, atributos e bônus agregados do equipamento.
- **Testes:** status no diálogo, atributos/vitais do record e uso de poções de vida/mana/stamina com clamp; suíte completa com **230 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado nesta fatia; o último E2E aprovado segue em `/tmp/pt-e2e-Cs5Ad2`.
- **Próximos passos:** transação de compra/venda, quests de NPC e efeitos especiais.

## Progresso — sistema de party (2026-12-20)

- **`server/party.py`:** `PartyRegistry` compartilhado com convites pendentes, limite de 6 jogadores, entrada/saída, expulsão e transferência de líder; `PartyMember` descreve nome, modelos, nível, vida e posição.
- **Protocolo (`server/protocol.py`):** constantes `PARTY_UPDATE/REQUEST/JOIN/PLAYUPDATE/RELEASE/COMMAND` e empacotadores de `PARTY_REQUEST` (`smTRANS_CHAR_COMMAND`, 52 bytes), `PARTY_UPDATE` (48 bytes + 180 por membro) e `PARTY_RELEASE`.
- **Sessão (`server/session.py`):** `PARTY_JOIN` cria convite ou aceita um pendente; `PARTY_COMMAND` trata sair, dissolver, expulsar e transferir líder. Atualizações usam as outboxes do `WorldHub`, então funcionam mesmo fora do AOI.
- **`PARTY_PLAYUPDATE`:** pacote de vida/nível/posição por membro enviado junto de cada `PARTY_UPDATE` e após mudanças de posição/vida, com throttle de 1 s (`party_update_interval` configurável).
- **Chat de party:** mensagens `@texto` chegam como `PARTY_CHATMSG`, são retransmitidas aos outros membros como `WHISPERMESSAGE` azul (`dwIP=4`) com o serial do remetente.
- **Servidor (`server/app.py`):** um `PartyRegistry` é compartilhado por todas as conexões.
- **Desconexão:** o servidor remove o jogador da party e dos convites pendentes antes de retirar sua presença do `WorldHub`, liberando ou atualizando os membros restantes.
- **Testes:** `tests/python/test_server_party.py` adiciona 6 testes (registro, pacotes, chat, fluxo convite/aceite/saída, throttle de posição e limpeza na desconexão); suíte completa com **236 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado nesta fatia porque o roteiro não abre a interface de party; o último E2E aprovado segue em `/tmp/pt-e2e-Cs5Ad2`.
- **Próximos passos:** trade e quests.

## Progresso — whisper privado (2026-12-20)

- **Comando:** mensagens `/:Nome texto` ou `/;Nome texto` são interceptadas antes do chat geral.
- **Entrega:** `WorldHub.find_by_name` localiza o destinatário; ele recebe `WHISPERMESSAGE` azul (`dwIP=1`) com `From> Remetente: texto`, e o remetente recebe `To> Destino: texto`. Nome inexistente ou sem texto gera resposta de sistema (`dwIP=0`).
- **Testes:** novo `tests/python/test_server_whisper.py` cobre entrega entre duas sessões, busca case-insensitive, destinatário online sem mensagem e nome inexistente; suíte completa com **237 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado nesta fatia; o chat geral do roteiro não usa prefixo de whisper. Último E2E aprovado em `/tmp/pt-e2e-Cs5Ad2`.
- **Próximos passos:** trade, quests e loja transacional.

## Progresso — quests por chat (2026-12-20)

- **`server/quest.py`:** `QuestDefinition`/`QuestLog` com quests iniciais “A Word with Derik” (falar com Derik; recompensa 50 ouro + 50 HP) e “Tonic for Buma” (entregar `PS101`; recompensa 30 ouro + 30 MP), incluindo disponibilidade, aceite, abandono, conclusão e consumo do item exigido.
- **Sessão (`server/session.py`):** comandos `quest list`, `quest accept <id>`, `quest complete <id>` e `quest abandon <id>`; valida o NPC mais próximo (`TALK_RADIUS`), atualiza o ouro do personagem e aplica a recuperação via `PARTY_POTION`.
- **Persistência:** `QuestLog.to_state/load_state` serializa ids ativos/concluídos; `GameStorage.save_quest_state/load_quest_state` grava JSON atômico em `quests/<código>/<nome>.json`. O record carregado restaura o log e cada `RECORDDATA` salvo persiste o estado atual.
- **Menu no diálogo:** `[3] Quest` lista quests disponíveis do NPC e ativas; `accept <id>`, `complete <id>` e `abandon <id>` funcionam pelo diálogo, e a conclusão dispara o callback da sessão que concede ouro e recuperação.
- **Testes:** `tests/python/test_server_quest.py` adiciona 6 testes (log, requisito de item, roundtrip de estado, armazenamento e fluxo por chat com recompensa) e `test_server_dialogue.py` cobre aceite/conclusão pelo menu; suíte completa com **246 testes verdes** (5 execuções consecutivas após um flake inicial não reproduzido), 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado nesta fatia; o último E2E aprovado segue em `/tmp/pt-e2e-uXbTVP`.
- **E2E:** não reexecutado nesta fatia; o roteiro atual não envia comandos de quest. Último E2E aprovado em `/tmp/pt-e2e-Cs5Ad2`.
- **Próximos passos:** menu de quest dentro do diálogo do NPC, persistência do log e interface de quest do cliente.

## Progresso — NPCs compartilhados no WorldHub (2026-12-20)

- **Mundo compartilhado (`server/world_hub.py`):** o hub mantém um `WorldState` próprio para NPCs (`npc_world`), em vez de cada sessão criar instâncias separadas.
- **Sessão (`server/session.py`):** com hub, entrada no mundo, `GETPLAYERINFO`, diálogo e quests usam o mundo de NPCs do hub; sem hub, mantém o mundo local dos testes. Ao entrar, todos os NPCs existentes são anunciados (não só os recém-criados), preservando os mesmos seriais após reload.
- **Teste:** duas sessões no mesmo hub recebem os mesmos 3 seriais de NPC e a segunda consegue consultar a info de um NPC criado pela primeira.
- **Validação:** **242 testes Python** e 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** a primeira execução falhou por timeout na criação do personagem (antes do mundo); a repetição passou por completo, com spawn de 3 NPCs, chat, clã, POSITION, reload e keepalive; artefatos em `/tmp/pt-e2e-uXbTVP`.
- **Próximos passos:** posições/catálogos de NPC por área e persistência do mundo.

## Progresso — peso por origem no consumo (2026-12-21)

- **Sessão:** `_consume_item` reduz o peso conforme a origem: item do record usa o próprio peso (poção conta 1 por unidade, igual a `_record_weight`), item da loja usa o peso do catálogo e item equipado usa o catálogo.
- **Testes:** uso de item do record com peso 7 (catálogo 5) zera o peso; testes de poção e de uso pela loja seguem verdes.
- **Suíte:** 305 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; mudança interna de contabilidade. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — POSITION sintético autenticado no E2E (2026-12-22)

- **Problema:** o runner abria um WebSocket separado e enviava `POSITION` sem login; com o portão pré-login o servidor recusava (`packet before login`).
- **Correção:** `encodeLoginPacket` em `tests/e2e/lib.js` faz o login (`player`/`secret`) e o runner espera `ID_SETUSERINFO` antes de mandar o `POSITION` sintético.
- **E2E completo aprovado:** login, criação de personagem, mundo, chat, clã, `POSITION` pelo bridge, reload/seleção de personagem e keepalive. Artefatos em `/tmp/pt-e2e-ETOUnc`.
- **Testes:** novo caso do helper no `node --test`; suíte Python continua verde.

## Progresso — monstros do campo (.spm + .inf) no mundo (2026-12-23)

- **`server/field_monsters.py`:** `MonsterCatalog` indexa os `GameServer/Monster/*.inf` pelo nome coreano (`*이름`) e inglês (`*Name`), sem diferenciar maiúsculas; `load_field_monsters` resolve cada `*출연자`/`*출연자두목` do `.spm` e mantém os nomes não encontrados em `missing`.
- **Sorteio e distribuição:** `choose(rng)` sorteia pela frequência do `.spm`; `counts(limite)` distribui o máximo simultâneo (`*최대동시출현수`) pelas frequências, sempre com pelo menos 1 por tipo resolvido e no máximo o limite; `spawn_definitions` gera as definições com deslocamentos em anéis para o catálogo do mundo.
- **`WorldSpawner` (`server/world.py`):** spawner contínuo com pesos, limite simultâneo, intervalo mínimo/máximo, lote (`*출현수`) e raio em volta do jogador; `WorldState.tick_spawner` respeita o intervalo e o limite, marca a área dos monstros e reinicia ao trocar de área (`forget_area`/`clear`). `FieldMonsters.to_spawner()` converte o plano, incluindo os chefes com peso 1.
- **Sessão:** cada `POSITION` chama o spawner (fora do modo shadow) e envia o grupo de `PLAYDATA` dos monstros criados.
- **CLI (`--spawn-field <arquivo.spm>`):** carrega o `.spm`, resolve os monstros em `GameServer/Monster` (raiz do `--game-server`) e instala o spawner no mundo; o log informa tipos, limite, intervalo, lote e nomes sem `.inf`.
- **Exemplo real:** `mine-1.ASE.spm` resolve os 8 tipos + o chefe 툴라 (limite 120, intervalo 5–30, lote 2).
- **Testes:** índice coreano/inglês e ausência, limite/intervalo/chefe do `.spm`, sorteio ponderado determinístico, distribuição com limite menor que o número de tipos, deslocamentos únicos, `to_spawner`, validação do spawner, intervalo/limite, lote/posições, área/descarte e o spawn na sessão.
- **Suíte:** 643 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — clãs com persistência legada (2026-12-23)

- **`server/clan.py`:** `ClanRegistry` lê e grava `DataServer/Clan/clans.txt` no formato do `ClanInGame.cpp` (comentários, `NEXTID`, `CLAN`/`NOTE`/`FOUNDER`/`BELOW`/`MEMBER`/`END`, gravação por `clans.tmp` → `clans.txt` com `clans.bak`); sem arquivo principal, usa o backup.
- **Modelo:** `ClanMember` (nome, conta, rank 0 membro / 1 sub-chefe / 2 dono, job, nível, entrada) e `Clan` (número 1..999999, nome, nota, fundador, registro, dinheiro, pontos, versão da marca, início da contagem mínima).
- **Regras (`ClanRules` a partir do `ServerConfig`):** nível e dinheiro para criar, mínimo de membros, dias até remover, máximo de donos/sub-chefes/membros e marca por sub-chefe.
- **Marcas:** `DataServer/Clan/Mark/<numero>.bmp` (32x32 24-bit validado como no legado); número = `100000000 + versão*1000000 + id`; escudo padrão gerado a partir de um hash do nome. Trocar a marca sobe a versão, apaga a antiga e salva.
- **Operações:** criar, convidar, sair, dissolver (fundador) ou sair (outro dono), expulsar com regras de hierarquia, mudar rank com limites, dinheiro/pontos do clã e remoção por inatividade (`DataServer/Clan/removed.log`).
- **Códigos legados:** 1 feito, 0 recusado, 100 inválido, 2 já em clã, 3 nome inválido/em uso, 4 cheio/limite, mantendo as proteções do fundador e do dono.
- **Sessão (`server/session.py`):** as páginas web do protocolo são atendidas de verdade (`isClanMember`, `isCheckClanJang/Name/Num/won`, `clanInsert`, `clanInsertClanWon`, `GetAllMyClanMember`, `clanRemove`, `clanWonRelease`, `clanWonSelfLeave`, `ClanSubChipUpdate/Release`, `clanChipChange`, `isKflag`/`isPflag` e a marca BMP), com nomes em cp949.
- **Janela do clã:** `_handle_clan_ui` monta o JSON documentado no `ClanInGame.cpp` (`open`, `msg`, `rules`, `me`, `clan` com marca/base64 e `members`) e executa as ações `rank`/`kick`/`leave`/`disband` com as mesmas mensagens do legado.
- **Marca e chat:** `_handle_clan_mark` grava a marca no clã do personagem; o chat ganhou `/clan list`, `/clan owner|vice|member <nome>`.
- **SOD2INFO:** páginas de SOD completas - `sod2info` com ``index=1`` retorna página do arena (donos, taxas, membros) e ``index=3`` retorna top 10 clãs da temporada, ambos com formatação cp949 compatível ao legado. Índices inválidos retornam `Code=104`. Implementado em `server/session.py:_clan_page_sod2info` baseado em `Page_sod2info` do ``[project]/src/ClanInGame.cpp``.
- **Testes:** criação e regras, nome de clã, roundtrip do arquivo, leitura do legado com correção de fundador/nota, fallback para backup, convite, saída, dissolução, expulsão, ranks, dinheiro, marca, contagem mínima e remoção; na sessão: criação/página de membro, marca BMP, JSON com ações da janela, convite exigindo alvo online e comandos de chat.
- **Suíte:** 629 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — atualização do clã no cliente (CLAN_UPDATE) (2026-12-23)

- **Protocolo:** `smTRANSCODE_CLAN_UPDATE` (0x50320C10) e `pack_clan_update` (`smTRANS_COMMAND` com `WParam` = serial do personagem, como o `ClanRefreshPlayer` do `ClanInGame.cpp`).
- **Sessão:** `_notify_clan` envia o comando aos jogadores online (pelo `WorldHub`) depois de criar o clã, convidar, mudar rank (janela do clã e `/clan`), expulsar, sair e dissolver; o cliente recarrega os dados do clã (`Updatecldata`).
- **Testes:** layout do comando (com wrap do serial) e notificação por jogador afetado (criador, convidado, rank, expulsão, fundador que não pode sair e dissolução).
- **Suíte:** 653 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — itens no chão (drop, exibição e coleta) (2026-12-23)

- **`server/ground.py`:** `GroundItems` (thread-safe) guarda até 200 itens com serial, `sITEMINFO`, código, nome, posição, dono e dinheiro; posições repetidas são deslocadas em 8 unidades, o mais antigo sai quando enche, `snapshot(centro, raio, limite)` ordena por distância e devolve no máximo 16.
- **Protocolo:** `smTRANSCODE_PLAYITEM` (lista visível), `smTRANSCODE_PUTITEM` (ação de pegar) e `smTRANSCODE_THROWITEM` (jogar no chão); `pack_play_items` (`smTRANS_ITEMS`, 16 bytes de cabeçalho + `TRANS_ITEM` de 92), `parse_action_item` (`smTRANS_ACITON_ITEM` de 28 bytes) e `parse_throw_item` (TRANS_ITEMINFO com posição e códigos de segurança).
- **Exibição:** a lista é reenviada no máximo a cada 5 s a cada `POSITION`, com raio de 4096; o cliente esconde sozinho o item após 10 s sem atualização.
- **Moeda de drop:** o dinheiro dos monstros agora vira uma moeda no chão (nome = valor, exigido pelo limite de dinheiro do cliente) e só é creditado quando o jogador pega (PUTITEM) e o cliente confirma (GETITEM).
- **Coleta:** valida alcance (4096), encontra o item pela posição exata enviada pelo cliente, remove do chão e entrega o `sITEMINFO` completo; moedas entram nos pendentes para o ack.
- **Jogar item:** valida o checksum do `sITEMINFO`, só aceita item que existe no record ou na loja do jogador, remove uma unidade, ajusta o peso e coloca no chão.
- **Shadow:** modo shadow não interage com o chão (nem pega nem joga).
- **Testes:** registro (add/find/remove, posição duplicada, ordenação/limite do snapshot, evicção, validação), protocolo (layout da lista, ação inválida, throw truncado/código errado) e sessão (moeda exibida, coleta, ack único, valor errado, sem item, fora de alcance, jogar item, checksum errado, limite→reserva).
- **Suíte:** 607 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — dinheiro dos drops entregue como moeda (2026-12-23)

- **Protocolo:** `SM_TRANSCODE_PUTITEM` (0x48470052) e `SM_TRANSCODE_GETITEM` (0x4847005A); `smTRANS_COMMAND_EX` ganhou `CommandEx`/`unpack_command_ex`, mais `pack_put_item` (TRANS_ITEMINFO de 568 bytes) e `parse_get_item` (valor = EParam ^ GETITEM ^ checksum).
- **Moeda:** código `0x05010100` (`sinGG1|sin01`), valor no offset 244 do `sITEMINFO` e o mesmo checksum de item usado no record (`item_checksum`).
- **Sessão:** `_grant_money_drop` sorteia o recebedor (party) e coloca a moeda no chão com serial do ledger de drops; o pendente `(código, head, checksum) -> valor` é criado na coleta e `_handle_get_item` credita uma única vez quando o valor reivindicado bate. Reivindicação duplicada, com valor errado ou sem pendente é rejeitada e registrada. Pendentes ficam limitados a 64 por sessão e são limpos no login.
- **Limite de dinheiro:** no teto de 1e9 o valor vai direto para a reserva hierárquica em vez de virar moeda (o cliente recusaria no seu próprio limite).
- **Testes:** layout do PUTITEM, parse do GETITEM, checksum da moeda, crédito único, rejeição de valor errado/replay, limite→reserva, moeda na party e supressão no modo shadow.
- **Suíte:** 594 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — admin por conta/personagem/IP com níveis (2026-12-23)

- **`server/admin.py`:** `AdminPolicy` lê `DataServer/admins.json` (`{"admins":[{"account","character","ip","level"}]}`), aceita IP exato ou CIDR (IPv4/IPv6 e IPv4 mapeado), compara conta/personagem sem diferenciar maiúsculas e devolve o maior nível que casa.
- **Níveis 1 a 5:** 1 jogador (todos), 2 depuração (logs, posição, informações), 3 moderador (jogadores, aviso global), 4 GM (dinheiro, EXP), 5 administrador (tudo).
- **Comandos:** `admin`/`gm help` (1), `pos`/`info`/`logs [n]` (2), `who`/`say <msg>` (3), `money <n>`/`exp <n>` (4); nível 5 tem acesso a todos.
- **Sessão:** o nível é calculado na hora com conta + personagem + IP do par TCP (`remote_ip`); `GETSTATUS` expõe `admin`. Sem entrada correspondente o jogador fica no nível 1.
- **Config inválida:** `admins.json` malformado é ignorado com aviso e nenhum admin é concedido. Pelo bridge WebSocket o IP visto é `127.0.0.1` (a origem real não é repassada ainda).
- **Testes:** IP/CIDR/mapeado, níveis por fator, validação do JSON, roundtrip, comandos por nível (negar/permitir), logs, who/say com hub, dinheiro/reserva, EXP e carregamento/erro no servidor.
- **Suíte:** 586 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — catálogo de NPCs por campo (2026-12-23)

- **`server/field_catalog.py`:** junta as posições/ângulos do `.spc` com os dados do script `.npc` de cada NPC fixo.
- **Resolução de caminho:** `resolve_script` interpreta `GameServer\npc\X.npc` relativo à raiz do GameServer, sem diferenciar maiúsculas/minúsculas (arquivos legados misturam `.npc`/`.NPC`), rejeita `..`/caminho absoluto e devolve `None` quando não existe.
- **Merge:** `merge_fixed_npc` mantém loja, armazém e nível do script; usa o nome do script (ou o do `.spc` quando o script cai no padrão "NPC") e o modelo do script com fallback para o do `.spc`. Script ausente/ilegível vira NPC simples com nome/modelo do `.spc`.
- **Testes:** resolução case-insensitive, rejeição de traversal/absoluto/inexistente, merge com e sem script e campo real `village-2.ase.spc` (36 NPCs, 5 lojas, 1 armazém `창고지기 아렌트`, primeiro `대장장이 거스`).
- **Spawn absoluto:** `NpcDefinition.fixed_position` (JSON) faz `ensure_catalog` ignorar a posição do jogador e usar `spawn_offset` como coordenada absoluta; `placed_definitions` converte os NPCs do campo nesse formato.
- **CLI:** `--field <arquivo.spc>` carrega o campo (somando ao `--world`, se houver) e `--game-server` define a raiz dos scripts (padrão: a pasta pai do campo). Com isso os NPCs reais nascem nas posições do mapa e loja/armazém funcionam pelo diálogo existente.
- **Próximo passo:** o mapeamento de área do cliente e o uso do ângulo do `.spc` foram concluídos (seção `field_map` abaixo); resta validar no cliente real.
- **Suíte:** 564 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — código de área do cliente e ângulo do .spc (2026-12-23)

- **`server/field_map.py`:** tabela `FIELD_NAMES` com os 94 mapas ativos na ordem do `sField` do `field.cpp` (o cliente manda esse índice como área em `POSITION`; `FieldCode = cnt`). `read_field_names` extrai a tabela do `field.cpp` real (ignorando linhas comentadas) e o teste garante que a embutida é idêntica.
- **Consultas:** `field_area` aceita número, nome ou caminho (`mine-1`, `72`, `Mine\mine-1.ASE.spm`) sem diferenciar maiúsculas, `field_name` faz o inverso e `field_files` resolve `spc`/`spm`/`spp` de um mapa em `GameServer/Field` (nomes legados com caixa mista).
- **`.spc` no mundo:** `NpcDefinition.angle` guarda o ângulo do `.spc` (roundtrip no `world.json`) e `ensure_catalog` passa esse ângulo ao NPC criado.
- **Área por campo:** `placed_definitions(placed, area=...)` marca os NPCs do `.spc` com a área do mapa, então eles só nascem quando o jogador está nela e saem ao trocar (`forget_area`).
- **CLI:** `--area <número|mapa>` resolve `Field/<mapa>.spc` e `.spm` a partir do `--game-server` (ou da pasta do `--field`) e preenche `--field`/`--spawn-field` quando não foram passados; área desconhecida ou sem arquivos é erro 2.
- **Exemplos reais:** `village-2` = 3 (Ricarten), `village-1` = 9 (Navisko), `sod-1` = 30, `mine-1` = 72.
- **Testes:** tabela igual ao `field.cpp`, índices conhecidos, caminhos/mapa, desconhecidos, resolução de arquivos com caixa mista, ângulo e área no catálogo, spawn por área na sessão e CLI (`--area` com `.spc` + `.spm` e erros).
- **Suíte:** 653 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — drops reais do .inf (2026-12-23)

- **`server/drops.py`:** `DropGroup` (chance em 1/10000, itens **ou** faixa de dinheiro) e `Drop`, com `roll(rng)` escolhendo um item ou um valor de dinheiro, validação e JSON.
- **`NpcDefinition.drop_groups`:** campo novo com roundtrip no `world.json` (entradas antigas continuam válidas).
- **`parse_monster_inf`:** as linhas `*아이템` agora viram grupos: probabilidade em 1/10000, nomes de item resolvidos via `item_code_from_name` (sem duplicatas, desconhecidos ignorados) e `돈 min max` como faixa de dinheiro.
- **Sessão:** grupos de item são entregues pelo mesmo fluxo dos drops normais (party, peso, auditoria). Grupos de dinheiro viram uma moeda dourada no chão (PLAYITEM) para o recebedor; ao pegar (PUTITEM) e confirmar (GETITEM) o servidor credita o valor. No limite de dinheiro o valor vai direto para a reserva.
- **Testes:** roll de item/dinheiro, chance zero/erro, validação, JSON, `BeeDog.inf` real (primeiro grupo 3500 de chance com 340–600 de dinheiro, segundo 10000 com `pl101`), roundtrip do catálogo e entrega/supressão na sessão.
- **Suíte:** 557 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — vida/mana/stamina/peso em 16 bits (2026-12-23)

- **Limite verificado:** `smCHAR_INFO.Life/Mana/Stamina[2]` e `Weight[2]` são `short` (máx. 32767) e o `TRANS_PLAYPOS` manda vida como `short`. No nível 1000 o orçamento de status é `99 + 999*5 = 5094` (+ bônus de quest), então vida/mana na casa dos ~25 mil e peso ~22 mil são plausíveis antes dos bônus de item: o estouro é possível, mas não garantido.
- **Reserva do bit de sinal (feito):** `parse_play_position` e `parse_record_header` agora leem esses campos como 16 bits sem sinal (`vital_value`/`VITAL_MAX`, 0..65535). Se o cliente gravou `-25536`, o servidor recupera `40000` exatamente.
- **Acima de 65535:** não há como reservar o que o cliente não envia; seria preciso alargar o campo no cliente (ou limitar os atributos). O servidor não perde mais a faixa 32768..65535.
- **Testes:** posição com vida máxima negativa recuperada, record com vida/mana/stamina/peso negativos recuperados e o teste antigo de vida negativa inválida continuando rejeitado.
- **Suíte:** 549 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — experiência para os 1000 níveis (2026-12-23)

- **Sem tocar na tabela:** `LevelTable.h` continua com 200 níveis; o servidor mapeia cada grupo de 5 níveis para uma linha antiga: `row = ceil(level / 5)` limitado a 200 (`server/experience.py`). Nível 1000 usa a linha 200 (EXP `157015477728989`).
- **`ExperienceTable`:** carrega os valores direto do `LevelTable.h` (ignorando comentários `//`), expõe `required(level)` e permanece monotônica de 1 a 1000. Níveis acima de 1000 ficam no teto; níveis <= 0 usam a linha 1.
- **CLI:** `python3 -m server.experience 1000` imprime nível, linha e EXP.
- **Testes:** parsing com comentários/linhas vazias, tabela vazia, mapeamento de fronteiras (1/5/6/10/11/200/201/995/996/1000/1001/0/-3), `required` com tabela sintética, tabela real (201 linhas, monotônica, nível 1000) e CLI.
- **Suíte:** 547 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — validação de skill points no record (2026-12-22)

- **Layout mapeado:** dentro de `sGAME_SAVE_INFO`, `RECORD_SKILL` em `save+28` (508 absoluto; 16 skills × BYTE), `RECORD_SKILL5` em `save+392` (872; 4 skills da tier 5) e `dwLevelQuestLog` em `save+144` (624). O bloco de skills termina exatamente no `SaveTime` (`save+96`), que já era conhecido.
- **`server/protocol.py`:** `RecordSkills`, `parse_record_skills`, `quest_skill_points` e `skill_point_issues`, espelhando `CheckSkillPoint` do cliente: no máximo **10 por skill** (tier 5 inclusive), orçamento normal `(Level-8)/2` + bônus de quest (bits 2/4/8) e orçamento elite `(Level-58)/2` compartilhado com a tier 5. `build_record` ganhou `skill_points`, `tier5_points` e `level_quest_log` para testes.
- **Sessão:** ao abrir ou salvar o record, o servidor valida as skills, registra `LOG.warning` com os problemas e expõe `skill_issues` no `GETSTATUS`. Continua consultivo: não reseta, não rejeita e não pune.
- **Contexto:** a tier 5 já existe neste cliente (`SIN_TIER5_FIRST=17`, 21 slots com o ataque normal) e o limite de 10 é por skill (`MAX_USE_SKILL_POINT`), não por tier.
- **Testes:** parse/build, cap por skill, orçamento normal/elite por nível, bônus de quest, integração com record inválido (logado) e válido (sem problemas).
- **Suíte:** 540 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — prestígio / novo game (2026-12-22)

- **Regra definida:** o cap passa a ser **1000** (`999 + 1`); ao chegar no topo o personagem volta ao nível 1 **mantendo tudo** (itens, conta, mapas, quests e skills), com um ciclo novo de 1000 níveis. Itens exclusivos com nível 1..1000 ficam para quem prestigiou. Morte comum não é permanente.
- **Servidor (`server/progress.py`):** `LEVEL_MAX = 1000`, `PrestigeState` (prestígio, maior nível visto, exp, último nível, desbloqueios derivados) e `PrestigeLedger`, que observa o nível do record, detecta `>= 1000 -> 1`, incrementa o prestígio, reinicia o ciclo (maior nível volta a 1) e persiste em `DataServer/prestige/<personagem>.json` de forma atômica.
- **Sessão:** `_remember_character_header` alimenta o ledger ao abrir/salvar o record; o estado do prestígio aparece no `GETSTATUS` (`prestige`, `prestige_max_level`, `prestige_unlocks`). O ledger é compartilhado pelo servidor.
- **Feito:** persistência, detecção, desbloqueios informativos e testes (default, roundtrip/clamp, ciclo, sem prestígio duplo, segundo ciclo, cap excedido, arquivo corrompido, nome inseguro, integração com o header e snapshot).
- **Cliente (pendente, não verificável aqui):** estender `LevelTable.h` para 1000 níveis, `CHAR_LEVEL_MAX` 1000 no build em inglês, reset mantendo os dados, salvar o record no nível 1000 **antes** do reset (para o servidor observar), liberar mapas/quests/skills e implementar nível de item 1..1000 com drops exclusivos.
- **Decisão em aberto:** a curva de EXP pós-prestígio (tabela repetida por ciclo vs. soma dos 1000 níveis por nível) e onde o contador de prestígio é gravado no record.
- **Suíte:** 531 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — scripts de NPC (.npc) (2026-12-22)

- **Nome de item → código:** `item_code_from_name` em `server/item_requirements.py` inverte `item_code_name` (`"PL101"` → `0x04020100`) usando a tabela de famílias; aceita maiúsculas/minúsculas e espaços e rejeita prefixo/índice inválidos.
- **`server/npc_info.py`:** `parse_npc_script`/`load_npc_script` leem o script legado e montam `NpcDefinition` com nome (inglês se houver, senão coreano), modelo, nível, `warehouse` (presença de `*아이템보관`) e `shop_items` resolvidos de `*무기판매`, `*방어구판매` e `*잡화판매`, sem duplicatas e ignorando `없음`/nomes desconhecidos.
- **Testes:** roundtrip do mapeamento para todas as famílias e índices (0, 1, 0x7F, 0xFF), tokens inválidos, script sintético, ferreiro real `ricarden-equip2.NPC` (primeiro item `wa101`) e armazém real `yura-warehouse.npc` (nível 100, `warehouse=True`, sem loja).
- **Próximo passo:** combinar as posições do `.spc` com os scripts `.npc` para gerar o catálogo real de NPCs do campo.
- **Suíte:** 520 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — dados de campo (.spp/.spm) (2026-12-22)

- **`server/field_info.py`:** leitura dos arquivos de campo do SrcServer.
- **`.spp` (pontos de nascimento):** `STG_START_POINT[200]` = `{int state; int x; int z}`; `parse_start_points`/`load_start_points` devolvem só os pontos ativos.
- **`.spm` (monstros do campo):** `parse_monster_spawn_text`/`load_monster_spawn_config` leem `*최대동시출현수`, `*출현간격` (mín/máx), `*출현수`, `*출연자 "nome" frequência` e `*출연자두목 "chefe" "acompanhante" qtd horas...`.
- **Reuso:** o tokenizador/decodificador do `server/npc_info.py` (aspas, `//`, UTF-8→CP949).
- **`.spc` (NPCs fixos):** vetor de `smTRNAS_PLAYERINFO[100]` (504 bytes cada: `size`, `code`, `smCHAR_INFO` de 464 bytes, serial, posição, ângulo e estado). `parse_fixed_npcs`/`load_fixed_npcs` devolvem nome, modelo, script, serial, posição, ângulo e estado, ignorando registros vazios (`code == 0`).
- **Testes:** amostra sintética, valores inválidos, arquivo real `mine-1.ASE.spm` (limite 120, intervalo 5–30, 8 monstros somando 100, chefe 툴라), `.spp` sintético e real `dun-1.ase.spp`, `.spc` sintético e reais `village-2.ase.spc` (36 NPCs, primeiro 대장장이 거스) e `fore-1.ase.spc`, arquivos curtos.
- **Próximo passo:** converter os NPCs fixos em entradas do catálogo (nome/modelo/posição já disponíveis; loja, armazém e quests dependem de interpretar os scripts `.npc`).
- **Suíte:** 515 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — anticheat em modo shadow (2026-12-22)

- **Política:** `enforcement` no `anticheat.json` aceita `log` (padrão, nada muda) ou `shadow`; `shadow_warning_threshold` (8) e `shadow_seconds` (120) controlam a entrada e a duração. Continua sem banimento, sem perda de itens/exp e sem apagar dados.
- **`ShadowTracker`:** conta advertências de rate dentro da janela, abre uma estadia ao atingir o limiar, zera as advertências na entrada (nova estadia exige novo ciclo), expira por tempo e é liberado no disconnect.
- **Sessão:** ao entrar, cria um mundo privado de educação (seriais `0x71xxxxxx`), spawna dois "Training Buma", envia mensagens explicativas e registra `shadow-enter`/`shadow-exit` no `rate_audit.jsonl`. Os pacotes desse mundo vão só para o jogador.
- **Nada punitivo:** os mobs atacam e o dano é mostrado (`HEALING`), mas a vida nunca chega a 0 nessa sala; drops, experiência e progresso de quest são suprimidos; ao sair, a vida é restaurada e os mobs são removidos.
- **Isolamento:** durante a estadia, a simulação do mundo shadow usa só a posição do jogador sombreado (não a lista do hub) e os "Training Buma" perseguem o jogador (aggro 8192, velocidade 2048); pacotes desse mundo nunca são transmitidos aos outros.
- **Fora por enquanto:** teletransporte/instância real (exige validar `WARPFIELD` e um campo existente no cliente) e exibição do estado shadow no painel.
- **Testes:** limiar, janela, expiração, release, configuração inválida, entrada com spawn, isolamento do jogador, piso de vida, supressão de recompensas, saída com restauração e modo `log` sem entrada.
- **Suíte:** 511 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — leitura de monstros (.inf) (2026-12-22)

- **`server/npc_info.py`:** tokenizador do formato legado (aspas preservando espaços e `\`, comentário `//` só fora de aspas), agrupamento de chaves `*` repetidas na ordem e `parse_monster_inf` convertendo para `NpcDefinition`.
- **Campos mapeados:** `*속성`→`monster`, `*모양파일`→`model_name`, `*Name`/`*이름`→`name` (inglês primeiro), `*레벨`, `*생명력`, `*공격력` (maior valor da faixa), `*방어력`, `*공격범위`→`stop_distance`, `*시야`→`aggro_radius`, `*이동속도`, `*경험치`→`exp_reward`.
- **Decodificação:** `decode_inf` tenta UTF-8 e cai para CP949; `load_monster_inf` lê do disco (encoding explícito opcional).
- **Fora por enquanto:** drops (`*아이템` usa nomes como `pl101`, que não são códigos numéricos únicos), `*골드`, resistências e skills. `attack_interval` fica 0 (ataque de monstros continua opt-in no `world.json`).
- **Testes:** 13 testes novos, incluindo o `22_BeeDog.inf` real (nível 22, vida 250, defesa 95, exp 2556, visão 360, alcance 110, velocidade 3, ataque 20).
- **Suíte:** 491 testes Python verdes, 6 Node verdes, `git diff --check` OK.

## Progresso — ataques de monstros (2026-12-22)

- **Mundo:** `NpcDefinition.attack_interval` (0 desliga) e `WorldState.monster_attacks` com alcance de parada e cooldown por `(monstro, alvo)`.
- **Sessão:** o monstro ataca o jogador dentro do alcance: envia animação de ataque, `HEALING` com `WParam` negativo (a vida desce), atualiza hub/party e envia `DEAD_PLAYER` quando a vida chega a 0.
- **Defesa:** o dano desconta o `defence` do equipamento e é limitado por `MAX_ATTACK_DAMAGE`.
- **Opt-in:** o catálogo padrão tem `attack_interval=0`; habilitar é só definir o campo no `world.json` (o E2E atual não é afetado).
- **Testes:** alcance, intervalo, alvo independente, remoção do histórico, desligado por padrão, dano real, morte e roundtrip do campo no JSON.
- **Suíte:** 478 testes Python verdes, 6 Node verdes, `git diff --check` OK.
- **Pendência:** validar no cliente o efeito de `HEALING` negativo e de `DEAD_PLAYER` (inferidos do código legado); o E2E não combate.

## Progresso — moeda hierárquica (2026-12-22)

- **Denominações:** `CurrencyWallet` com ouro, platina, mithril e oricalco; 1 unidade da moeda seguinte vale `CURRENCY_UNIT` (1 bilhão) da anterior, e a menor denominação normaliza ao encher.
- **Sessão:** o bolso visível continua em `character_money`, limitado a 1 bilhão; o excedente de `_add_money` vai para `money_reserve`, que converte automaticamente (ex.: 1 bilhão → 1 platina).
- **Gasto:** `_spend_money` gasta o bolso e, se faltar, quebra uma denominação maior da reserva; usado na compra de loja e no dinheiro enviado em troca. A validação de saldo considera bolso + reserva.
- **Cliente:** continua vendo só o ouro do bolso; a reserva é server-side e aparece em `_status_snapshot` (`money_reserve`, `money_reserve_display`). Sincronizar a reserva com o cliente exige pacote novo.
- **Persistência:** a reserva é salva por personagem em `DataServer/currency/<nome>.json` (escrita atômica) e recarregada no `GETRECORD`; falha de leitura/estrutura inválida gera aviso e zera a reserva.
- **Chat:** `money`, `wallet` ou `ouro` mostram o bolso e a reserva, ex. `Money: 123 gold; Reserve: 1 platinum`.
- **Testes:** cascata ao encher, quebra de denominações no gasto, falha sem alterar a carteira, roundtrip/validação, reset, overflow e gasto na sessão, persistência entre sessões, save inválido, nome inseguro e comando de chat.
- **Suíte:** 475 testes Python verdes, 6 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** execução completa revalidada com o código atual; artefatos em `/tmp/pt-e2e-ETOUnc`.

## Progresso — cap de dinheiro e progresso no chat (2026-12-22)

- **Dinheiro:** `MONEY_MAX` (2.000.000.000) limita créditos de troca, recompensa de quest e venda; o excedente é descartado com `LOG.warning`. O armazém recusa usuário/armazém acima do limite.
- **Chat:** `quest list` mostra o progresso de abate das quests ativas, ex. `(0/2)`.
- **Testes:** clamp e advertência de dinheiro, rejeição de armazém acima do cap e progresso na lista de quests.
- **Suíte:** 466 testes Python verdes, 6 Node verdes, `compileall` e `git diff --check` OK.

## Progresso — rates auditados (2026-12-22)

- **Auditoria:** excesso de ataques ou de pacotes agora também grava `DataServer/rate_audit.jsonl` com serial único `0x1xxxxxxx`, id, conta, personagem, tipo, contagem, limite e timestamp.
- **Painel:** a seção Auditoria ganhou as origens “Movimento” e “Rates (ataque/pacotes)”.
- **Sem punição:** continua apenas advertência em log; nada é bloqueado ou desconectado.
- **Testes:** persistência e recarga de seriais, linhas corrompidas, falha de escrita e registro gerado por excesso de pacotes na sessão.
- **Suíte:** 463 testes Python verdes, 6 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; o painel é coberto pelo teste de navegador dos Node. Última execução completa aprovada em `/tmp/pt-e2e-ETOUnc`.

## Progresso — experiência de monstros (2026-12-22)

- **Dados:** `NpcDefinition.exp_reward` no catálogo JSON; Wild Buma 30 e Elder Buma 80.
- **Pacote:** no abate o servidor envia `ADDEXP` (`smTRANS_COMMAND`) com `WParam=exp`, `LParam=serial do monstro` e `SParam=((exp*3 + serial*13)*2002)`, a mesma fórmula de validação do cliente legado; o level-up fica com o cliente.
- **Party:** membros dentro da distância de compartilhamento recebem `ADDEXP_PARTY`; o total é dividido igualmente e o resto fica com o matador.
- **Testes:** experiência solo e em party, checksum e serial no pacote, e roundtrip do campo no JSON.
- **Suíte:** 461 testes Python verdes, 6 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; o E2E não combate monstros. Última execução completa aprovada em `/tmp/pt-e2e-ETOUnc`.

## Progresso — compartilhamento de drops na party (2026-12-22)

- **Configuração:** usa o `*ENABLE_PARTYITEM` já lido do `server.ini`; desligado, o drop fica com quem matou.
- **Distribuição:** com party ativa, membros dentro de `PARTY_SHARE_DISTANCE` (1152, como o legado `PARTY_GETTING_DIST`) e com personagem carregado entram como destinatários; cada drop sorteia o destinatário inicial.
- **Fallback:** se o membro sorteado não puder carregar (peso/espaço), tenta os próximos; sem nenhum, a auditoria registra `delivered=false` para o matador.
- **Sessão compartilhada:** `WorldHub` guarda a conexão de cada jogador (`connection_of`) para a entrega direta entre sessões do mesmo processo.
- **Testes:** drop compartilhado com procedência do recebedor, desligado fica com o matador, distância e fallback por capacidade.
- **Suíte:** 459 testes Python verdes, 6 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; o fluxo E2E não cobre party/drops. Última execução completa aprovada em `/tmp/pt-e2e-ETOUnc`.

## Progresso — quests auditadas (2026-12-22)

- **Consumo:** o item exigido pela quest passa por `_consume_quest_item`, que registra o snapshot no log de recuperação (fonte `quest`) antes de sumir.
- **Recompensa:** dinheiro e item concedidos viram registros de procedência (`quest`) com head do item quando disponível.
- **Falha de entrega:** recompensa recusada por peso, espaço ou loja cheia também vai para o log de recuperação, em vez de sumir silenciosamente.
- **Sem punição:** tudo continua apenas em auditoria/log; nenhum item ou conta é bloqueado.
- **Testes:** cadeia de quests entregando poção e gerando recompensas auditadas, com perda de item registrada.
- **Suíte:** 455 testes Python verdes, 6 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a última execução completa aprovada está em `/tmp/pt-e2e-ETOUnc`.

## Progresso — cache LRU de chunks (2026-12-22)

- **Script:** `python3 tools/chunks.py` demonstra o cache; a API fica em `tools/chunks.py` (`ChunkCache`, `ChunkCoord`, `flat_world_generator`).
- **Memória limitada:** cada chunk é guardado já codificado pelo `cube_codec` (dicionário + ordem Z + RLE), com LRU e contadores de hit/miss/eviction/gerados.
- **Determinismo:** o gerador de exemplo usa hash estável de `(seed, coordenada global)`, então o mesmo chunk é idêntico independente da ordem de visita.
- **Uso:** `get`, `prefetch`, `contains`, `payload_size`, `clear` e `len`; `max_chunks` precisa ser positivo.
- **Streaming:** `stream_around(centro, raio)` carrega o cubo de chunks ao redor e `evict_around` descarta o que saiu do raio; com orçamento menor que o cubo, o LRU limita o working set ao `max_chunks`.
- **Deltas:** `set` marca um chunk modificado; deltas sobrevivem à evicção do LRU, são salvos/carregados em JSON (`save_deltas`/`load_deltas`) e validados na leitura.
- **Testes:** determinismo entre instâncias e seeds, paleta vazia, hit/miss, ordem LRU, prefetch/clear, streaming com descarte, orçamento, deltas após evicção e em disco e validação.
- **Suíte:** 449 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **Próximo passo:** plugar o cache no `WorldState`/streaming por área e medir working set e tempo de geração por chunk.

## Progresso — catálogo por área (2026-12-22)

- **JSON:** `NpcDefinition.area` (0 = global, N = só na área N) entra no schema do `world.json`.
- **Mundo:** `ensure_catalog(position, area=...)` controla o que já nasceu por `(definição, área)`, sem duplicar ao voltar para uma área.
- **Sessão:** o catálogo da área é criado ao entrar no mundo e quando o `POSITION` muda de área, enviando o grupo `PLAYDATA` aos jogadores da vizinhança.
- **Descarte:** ao sair de uma área, `forget_area` remove seus NPCs/mobs, respawns pendentes e chaves de spawn (globais permanecem); voltar recria a área. Isso mantém a memória limitada ao que está perto do jogador.
- **Testes:** spawn global/por área, idempotência ao revisitar, descarte/recriação, respawn pendente descartado e integração com `POSITION`.
- **Suíte:** 441 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; o catálogo padrão é todo global e não muda o fluxo atual. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — limites de ataque e pacotes (2026-12-22)

- **Ataque:** no máximo 20 ataques por segundo por padrão (`max_attacks_per_second`); o `RateTracker` conta a janela deslizante de 1 s e emite `LOG.warning` quando estoura, com throttle de 5 s (`rate_warning_interval`).
- **Pacotes:** no máximo 300 pacotes por segundo por padrão (`max_packets_per_second`), contados antes do decode em `handle_packet`.
- **Sem punição:** nada é bloqueado ou desconectado; apenas advertência no log do servidor e no painel.
- **Configuração:** os três campos entram no `DataServer/anticheat.json` e são validados (limite mínimo 1).
- **Testes:** janela do `RateTracker`, validação, config, advertência por excesso de ataques e de pacotes na sessão.
- **Suíte:** 439 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; nenhuma UI nova. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — anticheat de movimento (2026-12-22)

- **Módulo:** `server/anticheat.py` concentra `AnticheatConfig` (agora com limites de movimento) e o `MovementLedger`; `server/drops.py` reexporta a config para compatibilidade.
- **Detecção:** cada `POSITION` compara com a anterior na mesma área e calcula velocidade; limites de velocidade por nível, deslocamento grande (teletransporte) e intervalo mínimo entre pacotes geram advertência.
- **Auditoria:** só movimentos suspeitos viram registro em `DataServer/movement_audit.jsonl` (serial único, conta, personagem, nível, área, início/fim, distância, tempo, velocidade, timestamp e avisos), com throttle de 1 s por sessão.
- **Sem punição:** apenas `LOG.warning`; nada é bloqueado, expulso ou banido. Mudança de área reinicia a referência para não acusar warps legítimos.
- **Configuração:** `DataServer/anticheat.json` ganhou `max_player_speed`, `player_speed_per_level`, `max_teleport_distance` e `min_position_interval`.
- **Testes:** config, record, serial único, movimento normal sem registro, velocidade, nível, teleporte, intervalo, linhas corrompidas, falha de escrita e integração com `POSITION` na sessão.
- **Suíte:** 435 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; não há UI de movimento suspeito. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — venda auditada e visualizador de auditoria (2026-12-22)

- **Venda:** itens vendidos ao NPC geram registro `shop_sell` com código/head, preço recebido, NPC/serial e spot; o cap de loja soma compras e vendas.
- **API:** `GET /api/audit?name=drops|recovery&limit=N` devolve as últimas entradas dos JSONL (tail eficiente, limite 1..500, linhas inválidas ignoradas).
- **Painel:** seção “Auditoria” com seletor de origem, atualização e visualização das entradas.
- **Testes:** tail de arquivo grande, linhas inválidas, API de auditoria (200/400) e E2E do painel mostrando uma entrada de drops e trocando para recuperação vazia.
- **Suíte:** 424 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.

## Progresso — procedência e dinheiro do armazém (2026-12-22)

- **Integridade:** o dinheiro do header do pacote de armazém precisa bater com o campo embutido nos dados (`warehouse_money`); divergência é rejeitada sem salvar.
- **Procedência:** diferenças entre o armazém anterior e o novo geram registros `warehouse` (depósito) e `warehouse_withdraw` (retirada) para cada item e para o dinheiro, com NPC/serial, spot, timestamp e valor.
- **Anticheat consultivo:** cap de operações de armazém por janela, crescente com o nível; apenas `LOG.warning`, sem punição.
- **Testes:** depósito/retirada de item e dinheiro, caps por origem e rejeição de header divergente.
- **Suíte:** 421 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a UI do armazém não mudou. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — restauração de itens (2026-12-22)

- **Protocolo:** `append_record_item` insere um `RecordItem` comprimido no fim da lista do record, atualizando contagem e tamanho; valida lista cheia, espaço insuficiente e info grande demais.
- **Ferramenta:** `python3 tools/item_recovery.py list|show|restore` lê `DataServer/item_recovery.jsonl`.
- **Restauração:** `restore SERIAL --record Hero.sav --output Hero.restored.sav` reconstrói o item a partir do snapshot (info original em base64 ou `ItemInfo` mínimo), grava um novo arquivo e não sobrescreve sem `--force`; o record original fica intacto.
- **Segurança:** serial desconhecido, log ausente e saída existente retornam erro sem alterar nada.
- **Testes:** append no record, erros de limite/espaço/info, snapshot com e sem info, restauração sem tocar na origem, linhas corrompidas e CLI list/show/restore.
- **Suíte:** 419 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não se aplica; ferramenta offline de manutenção.

## Progresso — log de recuperação de itens (2026-12-22)

- **Arquivo separado:** `DataServer/item_recovery.jsonl`, independente da auditoria de drops/troca.
- **Itens descartados:** ao salvar o record, o bloco de itens jogados no chão (`sTHROW_ITEM_INFO`, 64×12 bytes) é lido e registrado com snapshot completo quando o item ainda está na sessão (código, head, checksum, quantidade, nome, preço, peso, posição e info em base64).
- **Aging e falhas críticas:** `record_item_loss(source, snapshot, reason=...)` é o ponto único para aging/erros; a fonte `aging` já é aceita e testada, mas o handler de aging do servidor ainda não existe (quando existir, basta chamar esse método com o resultado de falha).
- **Sem duplicação:** a identidade `(origem, código, head, checksum)` evita relogar o mesmo item a cada save.
- **Limites consultivos:** itens por janela, mesmo item repetido e item sem serial geram apenas `LOG.warning`; nada é apagado ou punido.
- **Configuração:** `DataServer/recovery.json` opcional (`window_seconds`, `max_items_per_window`, `max_same_item_per_window`).
- **Testes:** snapshot/config/registro roundtrip, serial único, dedup, recarga, linhas corrompidas, falha de escrita, parsing do bloco jogado no chão e hook de aging.
- **Suíte:** 412 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; não há UI de descarte/aging no fluxo E2E. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — procedência de drops, loja e troca com anticheat consultivo (2026-12-22)

- **Drops:** `NpcDefinition.drops` (`DropEntry` com código, chance, mínimo/máximo) entra no catálogo JSON; Wild Buma e Elder Buma têm drops padrão.
- **Serial único:** cada evento recebe um serial de auditoria de 32 bits na faixa `0x4xxxxxxx`; o item guarda seu próprio `item_head` (nos drops, o mesmo serial entregue ao item) e o `checksum` deriva dele.
- **Procedência:** `DataServer/drop_audit.jsonl` (JSONL) registra serial, id de auditoria, origem (`drop`/`shop`/`trade`), conta, personagem, nível, item/head, quantidade, monstro/serial, NPC/serial, contraparte, spot, área, timestamp, valor, entrega e avisos.
- **Loja:** cada compra bem-sucedida no NPC gera um registro com nome/serial do NPC, spot e valor pago.
- **Troca:** cada item recebido e o dinheiro creditado geram registros com a contraparte (nome do remetente no hub).
- **Anticheat inteligente:** janela deslizante por conta com cap de drops que evolui com o nível, cap de compras na loja, limites de itens/valor trocados, valor total, item repetido, monstro repetido, intervalo mínimo, valor alto para o nível e item sem serial.
- **Somente advertência:** exceder limites gera `LOG.warning` e o campo `warnings` na auditoria; nada é banido, expulso ou apagado. A entrega ainda respeita peso e espaço de poções.
- **Configuração:** `DataServer/anticheat.json` opcional com janela, caps de drops/compras/troca, valor, item/monstro repetido, intervalo e valor por nível.
- **Testes:** validação dos drops, rolagem, config, serial único/mascarado, recarga da auditoria, poda por janela, avisos por origem, linhas corrompidas, falha de escrita, entrega real por abate, excesso de peso, compra no NPC e troca com dinheiro.
- **Suíte:** 397 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; o painel e o fluxo E2E não usam drops ainda. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — editor de spawns no painel (2026-12-22)

- **Painel:** nova seção “Mundo (NPCs e monstros)” em `http://127.0.0.1:8088/` com editor JSON, recarregar, salvar e reiniciar o servidor.
- **API local:** `GET /api/world` devolve caminho e catálogo atual (padrão se o arquivo não existir); `POST /api/world` valida com `parse_world_catalog`, recusa catálogo vazio e grava `DataServer/world.json` de forma atômica.
- **Segurança:** mesma checagem de origem, `application/json` e limite de 64 KB do `/api/action`.
- **Fluxo:** editar → salvar → reiniciar o servidor aplica os novos spawns; sem reinício o mundo em memória continua o anterior.
- **Testes:** leitura do padrão, gravação/recarga, rejeição de catálogo vazio ou inválido, ausência de caminho e API HTTP (200/400/403/415).
- **Navegador:** `tests/e2e/monitor.test.js` abre o painel no Chrome headless com um `world.json` personalizado, confere a entidade na textarea, adiciona outra, salva, recarrega e valida o arquivo persistido sem erros de página.
- **Suíte:** 378 testes Python verdes, 5 Node verdes, `compileall`, `git diff --check` e sintaxe do JS do painel OK.

## Progresso — codec de cubos (2026-12-22)

- **Script:** `python3 tools/cube_codec.py` com `encode`, `decode` e `stats`; grade JSON de entrada `{"size":[x,y,z],"cubes":[...]}`.
- **Formato:** dicionário de cubos únicos + runs `[índice, repetições]` percorrendo a grade em ordem Z (Morton recursivo) ou linear; runs comprimidos com zlib, lzma ou sem compressão.
- **Resultado:** regiões repetidas viram um único run; a grade de teste 100×10×10 com um cubo ocupa menos de 300 bytes e reconstrói exatamente.
- **Validação:** tamanho inconsistente, versão desconhecida, índice fora do dicionário e runs que não cobrem a grade são rejeitados.
- **Testes:** ordem Z cobre cada célula uma vez, roundtrip com cubos compostos e três compressões, deduplicação, taxa de compressão e CLI.
- **Suíte:** 376 testes Python verdes, `compileall` e `git diff --check` OK.

## Progresso — login do git pelo navegador (2026-12-22)

- **Script:** `python3 tools/git_login.py --browser` sobe um formulário local, abre no navegador e salva `user.name`/`user.email` no repositório; `--global` grava em `~/.gitconfig`, e `--name/--email` continuam disponíveis para uso direto.
- **Sessão:** a identidade fica persistida no git config, então os commits seguintes não pedem login de novo.
- **Identidade do projeto:** como o repositório é um fork, a identidade correta é a do dono (`Mimimifu <130190513+Mimimifu@users.noreply.github.com>`, obtida da API do GitHub), configurada localmente.
- **Commit:** `data/config-json/` versionado em `cf8879bb`.
- **Testes:** validação, configuração local, formulário e fluxo HTTP no navegador.
- **Suíte:** 368 testes Python verdes.

## Progresso — conversor de configurações para JSON (2026-12-22)

- **Script:** `python3 tools/config_to_json.py` converte em lote `*.ini`, `*.npc` e `*.inf` de `[project]/dist/server` para JSON legível em `data/config-json/` (configurável com `--input`, `--output`, `--extensions`, `--limit`, `--dry-run`).
- **Formato:** preserva ordem, duplicatas e comentários; separa seções `[nome]`, pares `*CHAVE valores` e `chave = valor`, tipa inteiros/decimais e mantém strings como `007`.
- **Documentação:** cada entrada traz `name`, `canonical` (nome em inglês) e `description` quando a chave é conhecida; `schema.json` agrega contagem, arquivos e exemplos por chave; `index.json` lista fontes, saídas, encoding e chaves desconhecidas.
- **Cobertura:** 127 chaves documentadas e 54 desconhecidas em 2510 arquivos (44.094 entradas), incluindo configuração do servidor, NPCs, modelos de personagem e monstros.
- **Encoding:** detecta UTF-8, CP949/EUC-KR (textos coreanos) e Latin-1.
- **Suíte:** 358 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não se aplica; ferramenta offline de conversão.

## Progresso — catálogo do mundo em JSON (2026-12-22)

- **Formato:** `{"version": 1, "npcs": [...]}` com os campos de `NpcDefinition` (`name`, `model_name`, `spawn_offset`, `shop_items`, `monster`, `life_max`, `aggro_radius`, `move_speed`, `respawn_seconds` etc.).
- **Carregamento:** `python -m server` usa `DataServer/world.json` se existir, ou `--world caminho.json`; JSON inválido encerra com código 2, ausência mantém o catálogo padrão.
- **Código:** `load_world_catalog`, `parse_world_catalog`, `world_catalog_to_json`, `NpcDefinition.to_dict/from_dict`; `WorldState.catalog` alimenta `ensure_catalog` e `PristonServer(world_catalog=...)` aplica no `WorldHub`.
- **Uso:** dá para posicionar/tunar NPCs e mobs editando o JSON, sem mudar código; o painel de monitoramento segue só com start/stop/métricas/logs.
- **Validação:** entradas exigem nome, tipos corretos para números, flags e `spawn_offset` com três inteiros.
- **Suíte:** 349 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; o catálogo padrão continua idêntico quando não há JSON. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — retorno ao lar dos mobs (2026-12-21)

- **Mundo:** `WorldNpc.home` guarda o ponto de spawn; perseguir além do leash (2× aggro/parada) solta o alvo e o monstro volta para casa, parando lá.
- **Respawn:** herda a mesma posição como lar.
- **Testes:** perseguição, retorno após o jogador sair e parada em casa; home preservado no respawn.
- **Suíte:** 342 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; movimento usa o mesmo pacote já validado. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — peso na troca de poções (2026-12-21)

- **Sessão:** `_receive_trade_item` checa o peso máximo antes do ramo de poções; antes a poção recebida somava peso sem limite.
- **Comportamento:** se não couber, o item fica pendente no `TradeRegistry` e entra quando houver espaço (mesma regra de `trade_space` e espaço de poções).
- **Testes:** poção de 2 unidades com peso cheio fica pendente e entra ao liberar peso.
- **Suíte:** 342 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; regra de capacidade já coberta por testes de sessão. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — tick periódico do mundo (2026-12-21)

- **Servidor:** `PristonServer` agenda `_world_tick_loop` (1 s por padrão, configurável por `tick_interval`; 0 desliga) e cancela no `close`.
- **Efeito:** monstros perseguem jogadores e reaparecem mesmo com o jogador parado, sem depender de um pacote de posição; pacotes de movimento/respawn vão para quem está na vizinhança via `broadcast_near`.
- **Compatível:** o tick por `POSITION` continua; o controle por serial/tempo evita movimento ou respawn duplicado.
- **Testes:** respawn após o tempo, respawn sem jogadores (sem pacotes) e ciclo de vida da tarefa.
- **Suíte:** 341 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a lógica é a mesma já validada via pacote de posição. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — quest de abate (2026-12-21)

- **Domínio:** `QuestDefinition` ganhou `kill_target`/`kill_count`; `QuestLog` acompanha progresso por quest, exige a contagem para concluir e persiste em `kills`.
- **Conteúdo:** quest 4 “Buma Trouble” (Derik, após a quest 1): derrotar 2 Wild Buma por 60 de ouro.
- **Sessão/diálogo:** morte de monstro registra o abate e persiste; o menu mostra `(atual/máximo)`.
- **Testes:** progresso, bloqueio de conclusão, roundtrip e abate real via ataque.
- **Suíte:** 338 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; combate na UI não é coberto. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — personagem precisa pertencer à conta (2026-12-21)

- **Sessão:** `PLAYERINFO` é recusado com `FAILCONNECT` quando o nome não consta na conta autenticada, impedindo entrar no mundo com nome de terceiro.
- **Testes:** nome alheio recusado sem alterar o serial; nome da conta aceito. Testes de app/hub criam o personagem antes do `PLAYERINFO`.
- **Suíte:** 336 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; o fluxo real já seleciona um personagem da conta. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — troca de personagem limpa estado (2026-12-21)

- **Sessão:** ao abrir o record de outro personagem, a sessão encerra party/troca e limpa inventário equipado, diálogo, saudações e compra pendente; estado de quests é recarregado do arquivo do novo personagem.
- **Testes:** inventário equipado de `Hero` não vaza para `Mage`.
- **Suíte:** 335 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; troca de personagem não faz parte do roteiro. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — replay de ataque bloqueado (2026-12-21)

- **Sessão:** cada ataque precisa de `AttackCount` e `dwTime` estritamente maiores que os anteriores (paridade com o legado), impedindo reenvio do mesmo pacote para matar o mob mais rápido.
- **Testes:** o mesmo pacote de ataque aplica dano uma vez; a segunda tentativa é ignorada.
- **Suíte:** 334 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; proteção interna de combate. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — alcance máximo do ataque (2026-12-21)

- **Sessão:** o ataque valida que o alvo existe, é monstro e está a no máximo `MAX_ATTACK_RANGE` (16.384 unidades) do jogador, além do limite de dano.
- **Testes:** alvo distante não perde vida.
- **Suíte:** 333 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; validação de distância no combate. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — armazém exige NPC ativo (2026-12-21)

- **Sessão:** abrir ou salvar o armazém só funciona com o NPC de armazém selecionado (`active_npc` com `warehouse=True`), como já acontecia no menu de diálogo.
- **Testes:** sessão de armazém seleciona um keeper no setUp; abrir/salvar sem NPC ativo é recusado.
- **Suíte:** 332 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; o fluxo real já passa pelo NPC. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — crédito de troca preservado no record (2026-12-21)

- **Sessão:** o crédito de troca não é aplicado durante `GETRECORDDATA`/`RECORDDATA`; assim o record do cliente não sobrescreve itens recém-recebidos. O crédito é aplicado no próximo pacote.
- **Testes:** crédito permanece pendente após pacote de record e entra no estado no pacote seguinte.
- **Suíte:** 331 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; ordem interna de pacotes. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — crédito de troca com capacidade (2026-12-21)

- **Sessão:** o crédito de itens recebidos na troca agora respeita peso máximo e espaço de poções; o que não cabe fica pendente no `TradeRegistry` em vez de ser perdido ou estourar o limite.
- **Testes:** destinatário com peso cheio adia a arma; ao liberar espaço, o próximo pacote aplica o crédito e o peso sobe.
- **Suíte:** 330 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a troca exige dois clientes e UI. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — monstros fora do diálogo (2026-12-21)

- **Mundo:** mobs spawnam com estado de inimigo (`state=1`) e não são mais tratados como NPCs de conversa.
- **Sessão/diálogo:** `_nearest_npc`, `_select` e `_active_npc` ignoram monstros; `GETPLAYERINFO` de um mob devolve só os dados, sem saudação.
- **Testes:** estado do catálogo, alvo de diálogo recusado e ausência de saudação para mob.
- **Suíte:** 328 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; mudança de seleção de alvo. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — progresso de quest persistido (2026-12-21)

- **Sessão:** aceitar, concluir ou abandonar quest pelo chat e mudanças via diálogo gravam o estado em `storage.save_quest_state` imediatamente, sem depender do próximo save do record.
- **Testes:** aceite e conclusão persistem `active`/`completed` no arquivo da quest.
- **Suíte:** 326 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; persistência de domínio já coberta por testes. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — pacotes in-game exigem login (2026-12-21)

- **Sessão:** `handle_packet` recusa códigos de mundo antes da autenticação, exceto login, keepalive e gerenciamento de personagem (que mantêm suas próprias checagens legadas).
- **Testes:** `SET_OBJSERIAL` antes do login é ignorado; sessões de teste de mundo agora se declaram autenticadas.
- **Suíte:** 325 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; fluxo real já loga antes do mundo. Último E2E aprovado em `/tmp/pt-e2e-ETOUnc`.

## Progresso — mobs perseguem jogadores (2026-12-21)

- **Mundo:** `NpcDefinition` ganhou `aggro_radius`, `move_speed` e `stop_distance`; `tick_monsters(now, players)` move cada mob em direção ao jogador mais próximo dentro do raio, com delta de tempo limitado e sem ultrapassar o alvo.
- **Sessão:** cada `POSITION` roda o tick com as posições do hub (ou da própria sessão sem hub) e transmite os mobs movidos aos jogadores próximos.
- **Catálogo:** Wild Buma (raio 4096, velocidade 512) e Elder Buma (raio 6144, velocidade 256).
- **Testes:** perseguição com relógio controlado, parada no alvo e saída do raio; movimento transmitido na sessão.
- **Suíte:** 324 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** reexecutado em 2026-12-21 após o spawn/perseguição: aprovado, sem artefatos de falha; artefatos em `/tmp/pt-e2e-ETOUnc`.

## Progresso — morte e respawn visíveis na vizinhança (2026-12-21)

- **`WorldHub`:** `broadcast_near` entrega um pacote a todos os jogadores dentro da distância de visão.
- **Sessão:** com hub, o pacote de morte e o grupo de respawn vão para todos os jogadores próximos; sem hub, continuam voltando na resposta da própria sessão.
- **Testes:** alcance do broadcast e morte de mob entregue a dois jogadores.
- **Suíte:** 322 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; combate na UI ainda não está conectado. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — respawn e pacote de morte de mobs (2026-12-21)

- **Mundo:** `NpcDefinition.respawn_seconds`; ao morrer, o mob entra em `_pending_respawns` e `respawn_due(now)` recria a mesma entidade (serial, posição, ângulo) após o atraso. O catálogo default usa 10 s.
- **Sessão:** ataque fatal devolve um `PLAYDATAGROUP` com o estado de morte (`MOTION_STATE_DEAD = 0x120`); `POSITION` entrega os mobs respawnados ao cliente.
- **Testes:** respawn com relógio controlado e pacote de morte/respawn na sessão.
- **Suíte:** 320 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; combate na UI ainda não está conectado. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — spawn de mobs no mundo (2026-12-21)

- **Mundo:** `DEFAULT_MONSTER_CATALOG` (Wild Buma e Elder Buma) somado em `DEFAULT_WORLD_CATALOG`; `ensure_catalog` agora spawna 3 NPCs + 2 mobs, com vida inicial igual a `life_max`.
- **Modelo:** reutiliza o caminho real do modelo de Buma já usado pelo NPC Buma; ainda sem IA ou respawn.
- **Testes:** contagem de 5 entidades em app/sessão/hub e catálogo default com 2 monstros vivos.
- **Suíte:** 318 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; entidades extras são visíveis, mas a UI de combate não está conectada. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — base de mobs (2026-12-21)

- **Mundo:** `NpcDefinition` ganhou `monster`, `life_max`, `attack_power` e `defence`; `WorldNpc` carrega `life`; `WorldState.damage_monster` reduz a vida, ignora NPCs não-monstros e remove o monstro ao morrer.
- **Protocolo:** `ATTACK_DAMAGE` (`0x50322000`, `TRANS_ATTACKDATA2` de 92 bytes) com `parse_attack_damage` validando tamanho, código e campos principais.
- **Sessão:** o ataque só é aceito quando o serial atacante é o da própria sessão, o alvo é monstro e os poderes são válidos; o dano é limitado a `MAX_ATTACK_DAMAGE` (10.000) e a morte remove o mob do mundo.
- **Ainda falta:** spawn/AI de mobs no catálogo, pacote de morte/atualização para o cliente e drops/experiência.
- **Testes:** vida/dano/morte no mundo, parser do pacote, ataque aceito/recusado e morte no servidor.
- **Suíte:** 317 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a UI de combate não está conectada. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — campos de 32 bits com wrap (2026-12-21)

- **Protocolo:** `pack_char_command` e `pack_char_command2` aplicam `to_signed32` em `lparam`/`wparam`/`sparam`, evitando `struct.error` com valores acima de `0x7FFFFFFF` (ex.: safe key do `GETRECORDDATA` com serial 77).
- **Testes:** roundtrip de `0xFFFFFFFF`, `0x80000000` e `0x7FFFFFFF` nos dois packers, e falha de record com safe key alta.
- **Suíte:** 313 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; correção de serialização de campo. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — fuzz determinístico de pacotes (2026-12-21)

- **Teste:** `tests/python/test_server_packet_fuzz.py` envia payloads determinísticos (código × comprimento, incluindo 8/9/92/264/504/548/568/788/800 bytes) para 22 códigos de pacote, tanto em sessão vazia quanto autenticada com hub/party/troca, e falha se algo além de `ProtocolError` escapar.
- **Resultado:** nenhum `IndexError`, `struct.error` ou `ValueError` não tratado na superfície testada.
- **Suíte:** 311 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; é uma rede de regressão de robustez. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — serial duplicado recusado (2026-12-21)

- **`WorldHub`:** cada jogador registrado guarda o dono da sessão; registro com outro dono é recusado sem sobrescrever nome/posição, e `owner_of` expõe essa checagem.
- **Sessão:** `PLAYERINFO` com serial já pertencente a outra sessão responde `FAILCONNECT` e não altera o estado local; `SET_OBJSERIAL` só aceita serial livre ou do próprio dono, e `release_world` remove do hub todos os registros do dono (mesmo com `object_serial` adulterado).
- **Testes:** recusa de outro dono no hub, segundo `PLAYERINFO` com o mesmo serial, `SET_OBJSERIAL` de terceiro ignorado, liberação restrita ao dono e limpeza por dono.
- **Suíte:** 310 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; proteção de sessão concorrente. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — quests carregadas pelo nome canônico (2026-12-21)

- **Sessão:** ao abrir o record, o estado de quests é lido pelo nome canônico do personagem (ex.: `Hero`) retornado pela conta, não pela capitalização enviada pelo cliente (`hero`), que falhava no Linux.
- **Testes:** abertura com `hero` carrega `quests/.../Hero.json`.
- **Suíte:** 306 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; correção de caminho sensível a maiúsculas. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — nome de personagem validado (2026-12-21)

- **Armazenamento:** `save_record` e `load_character_record` recusam nomes com separador de caminho, controle ou `.`/`..`, fechando traversal em `userdata/`.
- **Sessão:** `PLAYERINFO` com nome inválido é rejeitado, o salvamento de record valida o nome do cabeçalho e a abertura de record recusa nome inseguro vindo da conta.
- **Conta:** entradas com nome inseguro são ignoradas na listagem e removidas na exclusão sem tocar em arquivos fora de `userdata/`.
- **Testes:** nomes inseguros no salvamento, no `PLAYERINFO` e em entradas de conta; suíte com **304 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; validação defensiva de nomes. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — senha offline atômica e privada (2026-12-21)

- **`OfflinePasswordStore`:** o `.pw` é criado com `O_CREAT | O_EXCL` e modo `0600`; se dois logins criarem ao mesmo tempo, o segundo reaproveita o arquivo existente em vez de sobrescrever.
- **Comparação:** `hmac.compare_digest` no lugar de `==`, evitando vazamento por tempo.
- **Testes:** modo privado e corrida de criação (senha certa e errada).
- **Suíte:** 303 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; mudança interna de autenticação offline. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — recompensa de quest com capacidade (2026-12-21)

- **Sessão:** a recompensa de item da quest agora respeita peso máximo e espaço de poções, e soma o peso ao estado quando o item é aceito; o consumo de itens (uso e entrega de quest) centraliza a redução de peso em `_consume_item`.
- **Testes:** peso somado após a recompensa e recompensa recusada com peso cheio (ouro e conclusão mantidos).
- **Suíte:** 301 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; regra interna de recompensa. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — venda vinculada ao item (2026-12-21)

- **Loja:** `ShopEntry` guarda `head`/`checksum`; `ShopLedger.add` aceita esses valores e `remove_matching` só remove quando ambos conferem (campos zero continuam coringa). A lista reutiliza o mesmo `head` por código na sessão, mantendo a identidade estável entre aberturas.
- **Sessão:** a compra registra `head`/`checksum` enviados; `_release_sold_item` tenta loja, depois record por identidade, e recusa se o código existe com identidade diferente; inventário é só fallback. A venda também exige `item_count == 1`, desconta o peso real da origem (peso do record ou do catálogo) e o uso de item confere `head`/`checksum` quando enviados (zero continua coringa).
- **Testes:** `remove_matching` e venda forjada com `head` errado recusada sem alterar ouro.
- **Suíte:** 300 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; mudança interna de venda. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — vida sincronizada na party (2026-12-21)

- **`WorldHub.update_life`:** atualiza `char_info` (vida/máximo) sob lock, com clamp em `0..0x7FFF`; `member_info` passa a refletir a vida atual.
- **Sessão:** `_handle_position` e `_apply_restore` sincronizam a vida no hub; `_apply_restore` centraliza o `PARTY_PLAYUPDATE` forçado e o carregamento do record também atualiza a vida no hub.
- **Testes:** playupdate de party com vida 70, `update_life` (sucesso, no-op e serial desconhecido) e cabeçalho do record.
- **Revisão NVIDIA:** três apontamentos sugeridos; nenhum procede após checagem (sessão é single-thread, `update_position` já usa lock e serial 0 é rejeitado no `register`).
- **Suíte:** 299 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; mudança interna de estado de party. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — equipamento inválido sem bônus (2026-12-21)

- **Inventário:** `stats_from(items)` centraliza a soma de bônus por performance; `InventoryState.stats` passa a usá-la.
- **Sessão:** `_equipment_stats` exclui itens equipados que não atendem nível/classe/atributos antes de montar o snapshot de status.
- **Testes:** soma direta em `test_server_world_inventory.py` e caso de nível 24 sem bônus / nível 25 com bônus em `test_server_item_requirements.py`.
- **Suíte:** 290 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; mudança interna de cálculo de bônus. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — poção em party (2026-12-21)

- **Sessão:** `_broadcast_party_potion` envia o pacote `PARTY_POTION` do efeito de poção aos outros membros da party via `WorldHub`, sem duplicar para o usuário que recebe a resposta direta.
- **Teste:** `test_potion_effect_broadcasts_to_party` cobre consumo no livro da loja, efeito em stamina e entrega ao membro 88.
- **Suíte:** 288 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; mudança interna de relay de party. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.
- **Modelos locais:** 1.7B e LFM A1B não compensam no hardware atual; a GPU não é o gargalo e a qualidade observada foi baixa.

## Progresso — orquestração local de modelos (2026-12-21)

- **Carga antes:** 24 CPUs, load 6,57, 23 GiB de RAM (12 GiB disponíveis), swap 6,7 GiB, sem GPU NVIDIA; o LM Studio mantém apenas um modelo carregado por vez.
- **DeepSeek-Coder-V2-Lite-Instruct (LM Studio, Q5_K_M):** 47,7 s para 166 tokens; implementou `ShopLedger.remove_count` corretamente, integrado com teste.
- **Granite 3B Code Instruct (LM Studio):** 59,9 s para 136 tokens; implementou `WarehousePacket.summary` corretamente, integrado com teste.
- **Implementação local:** `TradeRegistry.pending_pairs` feita nesta sessão, com teste.
- **Conclusão:** os modelos ajudam em tarefas pequenas e isoladas com instruções exatas, mas não compensam para trabalho com contexto do repositório. A GPU não é o gargalo; a memória (DeepSeek exige ~13,6 GB) limita a um modelo por vez.
- **Modelos pequenos adicionados depois (2026-12-21):** `deepseek-coder:1.3b` (48,0 s), `qwen2.5-coder:1.5b` (56,7 s) e `starcoder2:3b` (50,7 s) testados na mesma tarefa; nenhum entregou implementação correta (igualdade em vez de máscara de família, testes inválidos ou eco do prompt). Não recomendados.
- **`qwen3.5:4b` (2026-12-21):** 53,5 s para 473 tokens, a melhor qualidade dos pequenos — implementação correta, mas 2 dos 4 testes gerados usam códigos inválidos e falhariam. Só serve para rascunho isolado com revisão.
- **Helper NVIDIA:** `tools/nvidia_api.py` lê `NVIDIA_API_KEY` ou `apikey` do ambiente, sem chave no código; `NVIDIA120B.md` foi redigido para não conter segredo. Nenhuma chamada externa foi feita.
- **API NVIDIA validada (2026-12-21):** com a chave em `APIKEY` (arquivo ignorado pelo git), o `tools/nvidia_api.py` respondeu em 7,3 s e entregou `summary_counts` correto com 4 testes válidos — o melhor resultado entre os modelos testados; útil para tarefas isoladas enquanto a implementação principal segue local.
- **Testes:** 287 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK; E2E não reexecutado.

## Progresso — requisitos de equipamento na compra (2026-12-21)

- **Compra:** `_handle_buy_shop_item` valida nível, classe e atributos via `ItemRequirementCatalog.check` antes de debitar ouro; item fora do requisito é recusado.
- **Testes:** `test_shop_buy_rejections` cobre recusa de `0x02350100` (Lucidy, nível 5) com personagem nível 1 e compra com nível 5; `test_shop_buy_and_sell` corrigido para o NPC vender o item que o teste compra.
- **Suíte:** 286 testes Python verdes, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; mudança restrita à validação de compra. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — peso e restrições derivados do record (2026-12-21)

- **Peso:** ao carregar o record, o peso atual é recalculado pelos itens (poção usa `PotionCount`; demais usam o peso do item), em vez de confiar apenas no header.
- **Equipamento:** itens equipados no record passam por `ItemRequirementCatalog.check`, preenchendo `equipment_issues` já no login.
- **Status:** `[5] Status` mostra os problemas de requisito quando existem.
- **Testes:** casos em `test_server_session.py` e `test_server_dialogue.py`; suíte com **286 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; mudança de estado interno coberta pela suíte. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — dinheiro do armazém (2026-12-21)

- **Conservação:** ao salvar o armazém, o servidor decodifica `WareHouseMoney`/`UserMoney` (XOR do cliente) e exige `ouro do personagem + dinheiro anterior do armazém == novo ouro + novo armazém`, impedindo criação de dinheiro pelo cliente.
- **Estado:** com a conservação válida, o ouro da sessão passa a ser o `UserMoney` informado; depósitos e saques são aceitos sem depender do record ser salvo antes.
- **Base:** primeira abertura usa o valor-base 2023 do próprio cliente (`WAREHOUSE_BASE_MONEY`).
- **Testes:** `test_server_warehouse.py` cobre depósito válido, tentativa inválida e saque; suíte com **285 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a UI do armazém não é coberta pelo roteiro. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — armazém conectado à sessão e ao NPC (2026-12-21)

- **Sessão:** `OPEN_WAREHOUSE` responde com o `TRANS_WAREHOUSE` carregado do disco (ou vazio) e `WAREHOUSE` valida o checksum, salva o blob atômico e ignora pacotes inválidos.
- **NPC:** `NpcDefinition.warehouse` marca o Guard; o menu `[6] Warehouse` abre o armazém apenas nesses NPCs (Buma continua recusando).
- **UI:** o texto do menu passou a listar `[6]` e a opção inválida orienta 1–6.
- **Testes:** `test_server_warehouse.py` cobre abertura/salvamento pela sessão, pacote inválido e abertura pelo chat; suíte com **284 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a UI do armazém não é coberta pelo roteiro. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — armazém: modelo, pacote e persistência (2026-12-21)

- **Modelo (`server/warehouse.py`):** `sWAREHOUSE` de 78816 bytes (100 `sITEM`), parsing de itens ocupados (código, serial, checksum, nome, peso e preço), checksum idêntico ao do cliente (char com sinal × índice) e pacote `TRANS_WAREHOUSE` de 48 bytes de header + dados comprimidos em Z/NZ.
- **Persistência:** `GameStorage.save_warehouse/load_warehouse` grava o blob bruto de forma atômica em `warehouse/<código>/<nome>.bin`, com validação de nome e tamanho.
- **Testes:** novo `tests/python/test_server_warehouse.py` cobre checksum, parsing, roundtrip do pacote, erros de código/tamanho/dados corrompidos e persistência; suíte com **281 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a UI do armazém ainda não está conectada. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.
- **Próximos passos:** conexão com a sessão e o NPC concluída na fatia seguinte.

## Progresso — rollback de troca (2026-12-21)

- **Transferências rastreadas:** `TradeRegistry` guarda cada transferência (remetente, destinatário, dinheiro, itens) e marca quando o crédito é reivindicado.
- **Cancelamento:** ao desfazer o par, créditos ainda não reivindicados são removidos do destinatário e devolvidos ao remetente; se o destinatário já reivindicou, a transferência permanece (como no fluxo legado de compromisso).
- **Testes:** `test_server_trade.py` cobre rollback antes do claim e manutenção após o claim; suíte com **277 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a troca exige dois clientes e UI. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — posse de itens na troca (2026-12-21)

- **Liquidação:** ao processar uma `TRADE_ITEMKEY` inédita, o servidor remove os itens do remetente (record, livro da loja ou inventário), credita o destinatário e só então retransmite com sucesso; chaves repetidas são retransmitidas sem novo débito.
- **Poções:** a quantidade é decodificada do checksum ofuscado do cliente e conferida contra a posse total; o destinatário recebe o stack no livro da loja.
- **Equipamentos:** o destinatário recebe uma entrada com código/serial/checksum preservados; o crédito é aplicado no próximo pacote processado pela sessão dele.
- **Peso:** o débito do remetente e o crédito do destinatário ajustam o peso (poção só quando entra no livro); rollback devolve o peso; testes verificam arma e poção.
- **Testes:** `test_server_trade.py` cobre transferência de arma e poção, crédito no destinatário e reenvio sem duplicar; suíte com **275 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a troca exige dois clientes e UI. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — liquidação de dinheiro na troca (2026-12-21)

- **Servidor:** ao receber uma `TRADE_ITEMKEY` válida e inédita, o servidor debita o dinheiro do remetente e credita o destinatário no `TradeRegistry`; o crédito é aplicado na próxima sessão do destinatário processar um pacote.
- **Anti-repetição:** assinaturas de chaves já processadas são guardadas por jogador e limpas no aceite/cancelamento, evitando débito duplicado quando o cliente reenvia a mesma chave.
- **Testes:** `test_server_trade.py` verifica débito/crédito, aplicação no próximo pacote do destinatário e reenvio sem duplicar; suíte com **275 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a troca exige dois clientes e UI. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.
- **Próximos passos:** posse e rollback concluídos nas fatias seguintes.

## Progresso — cadeias de quests e recompensa de item (2026-12-21)

- **Domínio:** `QuestDefinition` ganhou `required_quest` e `reward_item`; a quest 3 (“Supplies for the Guard”) só fica disponível após a quest 1 e exige uma Mini Life Potion do Guard.
- **Sessão:** a recompensa centralizada em `_grant_quest_reward` concede ouro, item (via livro da loja) e restauração; usada tanto pelo comando `quest complete` quanto pelo menu de diálogo. O comando também passou a consumir itens do record/loja.
- **Testes:** casos novos em `test_server_quest.py` para pré-requisito, cadeia e item de recompensa; suíte com **275 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a UI de quest não é coberta pelo roteiro. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — validação da troca (2026-12-21)

- **Protocolo:** `parse_trade_item_key` decodifica `TRANS_TRADE_ITEMKEY` (264 bytes): remetente, destinatário, 20 pares de código/chave/soma e o dinheiro (valor real + 193).
- **Servidor:** antes de retransmitir a chave, valida o dinheiro contra o ouro da sessão e cada item contra o record, livro da loja ou inventário da sessão (código/serial/checksum quando disponíveis; poções por código).
- **Testes:** `test_server_trade.py` cobre chave válida, dinheiro acima do saldo, item não possuído e poção vinda da loja; suíte com **273 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a troca exige dois clientes e UI. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.
- **Próximos passos:** dinheiro, itens e rollback concluídos nas fatias seguintes.

## Progresso — troca entre jogadores (2026-12-21)

- **Registro (`server/trade.py`):** `TradeRegistry` controla pedidos pendentes e pares ativos, impede troca consigo mesmo ou com jogador já ocupado, cancela por par e lista os pares.
- **Sessão:** `TRADE_REQUST` (pedir/aceitar/confirmar/cancelar) e os pacotes `TRADEITEMS`/`TRADE_ITEMKEY`/`TRADE_READYITEM` são retransmitidos ao parceiro via `WorldHub`, com validação de remetente, destinatário e par ativo.
- **Desconexão:** `cleanup_trade` desfaz o par e avisa o outro jogador com um pedido de cancelamento; o app compartilha o registro e chama a limpeza no encerramento da conexão.
- **Testes:** novo `tests/python/test_server_trade.py` cobre registro, handshake, relay, remetente forjado, destinatário errado, cancelamento e desconexão; suíte com **272 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a troca exige dois clientes e interação de UI. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — quests consomem itens do record/loja (2026-12-21)

- **Consumo:** `QuestLog.complete` aceita um consumidor (callable ou objeto com `consume`) e o diálogo passa a receber `_consume_item` da sessão.
- **Efeito:** quests com item obrigatório funcionam com itens comprados na loja ou vindos do record, não apenas com o inventário sincronizado por `INVEN_POSITION`.
- **Teste de integração:** compra da poção na Buma, aceite e conclusão da quest 2, verificando consumo, mana e ouro.
- **Testes:** suíte com **268 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a interação depende da UI do cliente. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — preço de venda por durabilidade (2026-12-21)

- **Protocolo:** `SellShopItem` agora expõe `Durability[0]/Durability[1]` do `sITEMINFO`.
- **Preço:** `sell_price` reproduz a fórmula do cliente (`(preço*razão + (preço-preço*razão)*0.25)/4`, limitada a `preço/4`), tratando durabilidade zero como 1.
- **Sessão:** a venda ao NPC usa a durabilidade enviada pelo cliente em vez do preço fixo.
- **Testes:** casos em `test_server_item_info.py`; suíte com **267 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; venda depende da UI da loja. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — uso de itens do record/loja (2026-12-21)

- **Consumo unificado:** `_consume_item` procura o item no inventário da sessão, depois nos itens do record (decrementando o stack) e por fim no livro da loja.
- **Uso (`USEITEM_CODE`):** poções compradas ou vindas do record agora aplicam o efeito, reduzem o peso e atualizam o stack; antes só itens sincronizados por `INVEN_POSITION` funcionavam.
- **Testes:** casos novos em `test_server_dialogue.py` e `test_server_session.py`; suíte com **266 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado nesta fatia; o uso de item depende da UI do cliente. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — capacidade de poções (2026-12-21)

- **Record:** `RecordHeader` lê `Potion_Space` (offset 348 do `smCHAR_INFO`) e `build_record` aceita `potion_space`.
- **Compra:** a compra de poção respeita `Potion_Space`, somando o que já existe no livro da loja e no record por código; o `[5] Status` mostra o espaço de poções.
- **Livro da loja:** `ShopLedger.potion_total` agrega os stacks de poção.
- **Testes:** casos estendidos em `test_server_protocol.py`, `test_server_shop.py` e `test_server_dialogue.py`; suíte com **265 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado nesta fatia; o offset novo fica dentro do `smCHAR_INFO` já validado. Último E2E aprovado em `/tmp/pt-e2e-fTHK7U`.

## Progresso — inventário do record (2026-12-21)

- **Parsing:** `parse_record_items` lê a lista de itens salva no record (entradas `sRECORD_ITEM` de 548 bytes comprimidas em Z/NZ), expondo contagem, posição, código, serial, checksum, preço, peso e nome.
- **Layout:** offsets derivados do layout legado (`smCHAR_INFO` 464 + `sGAME_SAVE_INFO` 512 + 64 `sTHROW_ITEM_INFO` + contadores), com validação de contagem, tamanho dos blocos e `DataSize`.
- **Sessão:** ao carregar/salvar o record, a sessão guarda os itens, reinicia o livro da loja (o record passa a ser a fonte de verdade), ajusta os slots livres e usa os itens do record na validação de venda.
- **Testes:** casos novos em `test_server_protocol.py` e `test_server_session.py`; suíte com **264 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** completo aprovado após a mudança em `/tmp/pt-e2e-fTHK7U` (login, criação, mundo, chat, clã, POSITION, autosave, reload e keepalive).

## Progresso — peso e limite de carga (2026-12-21)

- **Record:** `RecordHeader` agora lê `Weight[0]/Weight[1]` do `smCHAR_INFO` (offset 256) e `build_record` aceita `weight`/`weight_max`.
- **Sessão:** a sessão guarda o peso atual e o limite; a compra é recusada quando `peso + peso do item * quantidade` excede o limite, e o peso é somado na compra e subtraído na venda.
- **Limite:** usa o valor do record; se ausente/zero, calcula pela fórmula do cliente: `força*2 + saúde*1.5 + nível*3 + 60`.
- **Status:** o menu `[5] Status` mostra `Weight atual/máximo`.
- **Testes:** casos estendidos em `test_server_protocol.py` e `test_server_dialogue.py`; suíte com **261 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; o roteiro não cobre a UI da loja. Último E2E aprovado em `/tmp/pt-e2e-uXbTVP`.

## Progresso — venda ao NPC e sincronização de ouro (2026-12-21)

- **Venda (`SHOP_SELLITEM`):** `parse_sell_shop_item`/`pack_sell_shop_item` decodificam o `TRANS_ITEMINFO` de 568 bytes. O servidor valida mercador próximo, checksum do item, catálogo e posse (livro da loja ou inventário da sessão), bloqueia poção/quest/dinheiro e responde `smTRANS_COMMAND` com código, serial, checksum e preço de venda (preço do `OpenItem` / 4).
- **Ouro:** a venda soma o preço ao ouro da sessão; `SAVETHROWMONEY` agora é recebido e conferido contra o ouro do servidor (divergências são registradas, sem aceitar o valor do cliente).
- **Testes:** casos novos em `test_server_dialogue.py`, `test_server_item_info.py` e `test_server_shop.py`; suíte com **261 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a venda depende da UI da loja, não coberta pelo roteiro. Último E2E aprovado em `/tmp/pt-e2e-uXbTVP`.
- **Próximos passos:** validar compra/venda no cliente real; peso/limite de carga concluído na fatia seguinte.

## Progresso — loja comprável (2026-12-21)

- **Lista real:** ao escolher `[4] Shop`, o servidor envia o texto do NPC e pacotes `SHOP_ITEMLIST` com cada `sITEMINFO` comprimido, agrupados por tipo (arma, defesa, poção).
- **Compra (`SHOPTITEM`):** `parse_buy_shop_item`/`pack_buy_shop_item` decodificam o pedido do cliente no layout de 800 bytes (sITEM + contagem). O servidor valida NPC vendedor próximo, item vendido por ele, preço do `OpenItem`, quantidade (poções podem empilhar; equipamentos só 1), ouro e espaço no livro de inventário.
- **Resposta:** em caso de sucesso o servidor debita o ouro da sessão, registra a compra em `ShopLedger` e devolve o próprio pacote ao cliente, que o usa para adicionar o item ao inventário local.
- **Testes:** novos `tests/python/test_server_shop.py` e casos de compra/lista em `test_server_dialogue.py` e `test_server_item_info.py`; suíte com **257 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado; a loja exige interação de UI não coberta pelo roteiro. Último E2E aprovado em `/tmp/pt-e2e-uXbTVP`.
- **Próximos passos:** compra, venda e peso concluídos nas fatias seguintes; resta validar no cliente real.

## Progresso — codificador de itens e pacote de loja (2026-12-20)

- **Compressão (`server/compression.py`):** port fiel do formato Z/NZ do cliente (`EecodeCompress`/`DecodeCompress`), com roundtrip para dados vazios, zeros repetidos, bytes variados e limites de destino.
- **`sITEMINFO` (`server/item_info.py`):** monta os 532 bytes do item com código, nome, peso, preço, requisitos, recuperação e header autenticado. O checksum usa o mesmo algoritmo do cliente (`GetRefromItemCode`, incluindo `char` com sinal) e foi validado contra um harness C++ com o layout real.
- **Pacote de loja:** `pack_shop_item_list` gera `smTRANS_SELL_ITEM` (`SHOP_ITEMLIST`) com cada `sITEMINFO` comprimido.
- **Testes:** `tests/python/test_server_item_info.py` adiciona 5 testes (compressão, layout/checksum, OpenItem, compressão do item e lista da loja); suíte completa com **251 testes verdes**, 5 Node verdes, `compileall` e `git diff --check` OK.
- **E2E:** não reexecutado nesta fatia; a loja ainda não está conectada ao fluxo visual. Último E2E aprovado em `/tmp/pt-e2e-uXbTVP`.
- **Próximos passos:** lista, compra, venda e sincronização de ouro concluídas nas fatias seguintes.

## Progresso — pipeline de assets (PoC)

- Criado `assets-pipeline/convert_assets.py` (ferramentas open source):
  - `inventory`: inventário por extensão/tamanho.
  - `poc`: amostra de conversão WebP (libwebp via ImageMagick), JPEG compatível (libjpeg-turbo), Opus (FFmpeg/libopus) e Brotli (libbrotlienc/libbrotlidec via ctypes), com verificação de round-trip SHA-256.
  - `precompress`: árvore → sidecars `.br` (Brotli) com filtro por extensão.
  - Decodifica cabeçalhos “scrambled” do engine antes de converter: TGA `G8` e BMP `A8` (`smTexture.cpp`).
- Testes: `tests/python/test_asset_pipeline.py` (17 testes, `python3 -m unittest discover -s tests/python -v`) — todos verdes.
- Compatível sem alterar o wasm (`[project]/src/web/shrink_media.py`): 19 BMPs de loading `1920x1280 -> 800x600` (`7.4 -> 1.4 MB` cada, ~114 MB no total). Músicas já eram mono 22050 Hz, sem ganho.
- PoC em amostras reais (saída em `/tmp/opencode/asset-poc`, originais intactos):
  - TGA 2048x2048 com alpha: `16.0 MB -> WebP 286 KB` (1,7%).
  - BMP de loading 1920x1280 sem alpha: `7.0 MB -> WebP 395 KB` (5,5%) / `JPEG compatível 1.0 MB` (14,8%).
  - WAV `Intro.wav`: `6.2 MB -> Opus 2.0 MB` (32,5%, 48 kHz mono).
  - `.smd` grande: `76.5 MB -> Brotli 13.2 MB` (17,2%, round-trip verificado).
  - `.smb` grande: `32.7 MB -> Brotli 8.9 MB` (27,3%, round-trip verificado).
  - `data_manifest.txt`: `1.6 MB -> 424 KB` (25,4%).
  - `data_startup.pack`: `80.6 MB -> 39.2 MB` (48,6%).
- Limitação confirmada no cliente atual: só lê TGA/BMP não comprimidos, JPEG baseline e WAV PCM; não há decoder de WebP/Opus/KTX2. Para usar WebP/Opus em produção é necessário adaptar loaders C++/wasm (ex.: `createImageBitmap`/libwebp e Web Audio/libopus) ou manter apenas JPEG + Brotli/BMP/WAV.
- Próximos passos: definir lossless vs lossy e se o cliente será alterado; após decisão, integrar sidecars Brotli no `serve.py`/IIS, gerar lotes de conversão com hash/determinismo e rodar smoke Playwright com screenshots golden.

## Higiene de código e validação

Nenhuma saída de modelo (local ou remoto) é aceita por confiança; a garantia vem de checagem executável.

- Teste junto da implementação, cobrindo sucesso, recusa e limites.
- Funções pequenas, com responsabilidade única, sem comentário óbvio.
- Docstring apenas em API pública ou decisão não óbvia.
- Rodar `python3 -m unittest discover -s tests/python -q`, `compileall` e `git diff --check` antes de aceitar.
- Validar no cliente/E2E quando o comportamento for visível.
- Revisar o diff inteiro: modelo nenhum substitui leitura crítica.

## Progresso — Force Orb System (2026-12-24)

- **`server/force_orb.py`:** `ForceOrb` e `ForceOrbLedger` para gerenciar orbes de força por personagem. Orbes concedem bônus de dano (+25% por padrão) com duração configurável (padrão 1 hora). Persistidos em JSON em `DataServer/force_orb/`.
- **Sessão (`server/session.py`):** `_apply_attack_bonuses()` aplica o bônus do Force Orb ao dano de ataque. Comandos: `/get_forceorb` (ver status), `/LeeForce` (ativar/recarregar por 1 hora).
- **Servidor (`server/app.py`):** `ForceOrbLedger` injetado no `GameProtocol` via `PristonServer`.
- **Testes:** `tests/python/test_force_orb.py` (6 testes verdes) — criar/obter orb, expiração, adicionar segundos, comandos de chat.

## Progresso — Skill System (2026-12-24)

- **`server/skills.py`:** `SkillDefinition` (template com tier, nível requerido, custo de SP, cooldown, multiplicador de dano) e `SkillInstance` (rank, último uso, controle de cooldown). Registro global `SKILL_REGISTRY` com 12 skills default (Warrior e Mage, tiers 1-5).
- **`server/skill_ledger.py`:** `SkillLedger` gerencia skills aprendidas, ranks, pontos de skill ((nível-8)/2 por nível), tier 5 points, e cooldowns. `SkillLedgerStore` persiste em JSON em `DataServer/skills/`.
- **Sessão (`server/session.py`):** Comandos de chat: `/skills` (listar skills com pontos), `/skill <code>` (info detalhada), `/learnskill <code>` (aprender/upar skill). Dano de ataque aplica bônus multiplicativo por rank de skill.
- **Testes:** `tests/python/test_skills.py` (9 testes verdes) — registro, validação de tier, aprender skill, pontos insuficientes, max rank, cooldown, comandos de chat.

## Progresso — Combate com Bônus de Orb e Skills (2026-12-24)

- **Sessão (`server/session.py`):** `_apply_attack_bonuses()` combina bônus do Force Orb (+25% dano) e skills (multiplicador por rank) no dano de ataque base. Combate existente mantido: validação de serial, anti-replay, alcance máximo (`MAX_ATTACK_RANGE`), dano ao monstro, morte, EXP, drops.
- **Testes:** `tests/python/test_combat_skills.py` (4 testes verdes) — bônus do Force Orb, bônus de skill, bônus combinados, sem bônus.

## Progresso — Admin High Priority Commands (2026-12-24)

Implementados comandos de nível 1 (GM_CHEATS) faltantes para paridade com cliente WASM:

- **Spawn de monstros:** `/monster <nome> [count]`, `/mymonster <nome> [count]`, `/event_monster <nome> <min> <chance>`
- **Informações de área:** `/area_monster`, `/arena_monster`
- **Itens:** `/specific <código classe>`, `/itemdaysrevision <dias>`
- **Informações do jogador/servidor:** `/get_primitem`, `/get_currency`, `/get_potion`, `/get_expgametime`, `/get_event_level`, `/get_bosstime`, `/dm_info`, `/netlog`
- **Utilitários:** `/comic_player <nome> [min]`, `/player_sight [far]`, `/sod_view`, `/sod_enter <n>`
- **Blacklist:** `/show_blackuser`, `/reset_blackuser`, `/free_blackuser <nome>`

Comandos de nível 2-4 já existentes foram verificados: `/kill` (nível 2), `/init_premiumitem`, `/set_absorb`, `/set_pcbang` (nível 4).

- **Sessão (`server/session.py`):** Todos os handlers implementados com controle de acesso por nível admin. Comandos movidos do dicionário `browser_cmds` para processamento server-side.
- **Testes:** `tests/python/test_high_priority_commands.py` (24 testes verdes) — todos os comandos nível 1, controle de acesso por nível.

## Progresso — Spawn com coordenadas e painel admin de verdade (2026-12-24)

Correções do trabalho de GM/spawn de 2026-12-24, que estava incompleto no detalhe:

- **Comandos de spawn reais no servidor (`server/session.py`):** `/monster <nome> [quantidade] [x y [z]]`, `/mymonster <nome> [quantidade] [x y [z]]` e `/npc_spawn <nome> <quantidade> <x> <y> [z]` agora spawnam de verdade no mundo compartilhado (`WorldState.spawn`). O nome é resolvido no catálogo do mundo (exato, depois substring, case-insensitive; monstros e NPCs em catálogos separados, com mensagem de erro sugerindo o comando certo quando o nome é do outro tipo). Limite de 20 por comando; os clones são espalhados num círculo ao redor do ponto; o spawn usa a área do jogador e emite `PLAY_DATA_GROUP` para a vizinhança (`WorldHub.broadcast_near`). Sem coordenadas, o spawn vai para a posição do jogador; sem `z`, usa o `z` do jogador.
- **Tokenizer de chat com aspas:** `split_command_line` entende `/monster "Lord Hopy" 3 100 200 300` sem quebrar nomes com apóstrofo (`MrIm's100`); `split_int_tail` separa nome e inteiros finais (aceita negativos — as coordenadas do mundo são grandes e negativas).
- **Painel "Administração do Servidor" do monitor corrigido:** o envio anterior era um pacote de chat cru sem login — e o servidor descarta chat pré-login (`packet before login`), então o painel não fazia nada. Agora o monitor faz login de verdade: novo `server/admin_client.py` conecta por loopback, autentica como o personagem admin configurado (mesmo handshake do jogo: `ID_GETUSERINFO` → `PLAYERINFO`), envia o comando e devolve as mensagens do servidor. Credenciais em `admin_client.json` ao lado da pasta de dados (`{"account": ..., "password": ..., "character": ...}`), ou variáveis `PT_ADMIN_USER`/`PT_ADMIN_PASSWORD`/`PT_ADMIN_CHARACTER`, ou `--admin-client <arquivo>`. Sem credenciais o painel responde 502 com instrução clara. `server/protocol.py` ganhou `pack_player_info`. O JavaScript do painel também tinha um `\n` literal que virava quebra de linha real dentro de uma string (quebrava todo o script da página) — corrigido e verificado no navegador.
- **Painel in-game de spawn (`admin.js`):** o envio anterior era um placeholder (`Module.ptChatInput` não existe). Agora o painel digita de verdade no chat (eventos de teclado sintéticos com `key`/`code`/`keyCode` no `document`, que é onde o SDL2 escuta) e **sempre copia os comandos para a área de transferência** como fallback (Ctrl+V), com aviso no painel. Cópias raiz e `[project]/src/web/admin.js` sincronizadas.
- **Segurança/higiene:** `admin_client.json` e `field_json_exports_server/` no `.gitignore`; o painel continua sem autenticação própria por design (bind em 127.0.0.1) — quem tem o arquivo tem os poderes do personagem admin.
- **Testes:** `tests/python/test_admin_spawn.py` (26 testes: tokenizer, parsing, spawn real no mundo, limites, nível de acesso), `tests/python/test_admin_client.py` (14 testes: credenciais, handshake real contra servidor efêmero, `/api/admin` com/sem credenciais) e `tests/python/test_high_priority_commands.py` atualizado para o comportamento real. Novo e2e `tests/e2e/admin.test.js` (painel Commands no navegador: montar/limpar lista e clipboard). O e2e do monitor (`tests/e2e/monitor.test.js`) voltou a passar. Suíte: 767 testes Python verdes.

Observação operacional: o spawn pelo painel in-game precisa que o jogador esteja logado como admin no jogo (o chat vai pelo jogo); o painel do monitor usa a conta admin configurada em `admin_client.json`.

## Acompanhamento

- [ ] Fase 0 — Baseline, CI e scaffolds de teste
- [ ] Fase 1 — Estabilização do legado (soak/fuzz/crash)
- [ ] Fase 2 — Fundação do servidor Rust (gateway/protocolo/sessão)
- [ ] Fase 3 — Persistência e domínio (contas/personagens/inventário)
- [ ] Fase 4 — Mundo e protocolo de jogo (zonas/combate/clãs)
- [ ] Fase 5 — Pipeline de assets e chunks
- [ ] Fase 6 — Cliente streaming/leve (OPFS/workers/wasm modular)
- [ ] Fase 7 — Cutover, hardening e aposentadoria do `server.exe`

Regra de avanço: nenhuma fase começa sem a anterior com testes automatizados verdes em CI e critério de conclusão atendido.

## Progresso — Login admin simples por chat (2026-12-25)

- **`server/admin.py`:** `AdminEntry.matches_identity` (conta + personagem, case-insensitive, sem IP) e `AdminPolicy.identity_level` (maior `level` entre entradas que batem, `None` se nenhuma). Constantes `ADMIN_LOGIN_NAME = "admin"`, `ADMIN_LOGIN_PASSWORD = "123"` e `ADMIN_LOGIN_LEVEL = 4`.
- **`server/session.py`:** comandos `/login admin` e `/password 123`. Com a senha correta, se a conta+personagem atuais batem com uma entrada do `admins.json` (ignorando IP, inclusive vazio), libera o nível máximo entre 4 e o `level` da entrada; senha errada, falta de login ou conta/personagem fora do admins negam. O estado fica só na sessão e é limpo em `state.reset()` e na troca de personagem.
- **`admin.js` (raiz e `[project]/src/web/admin.js`):** ajuda atualizada com o login do servidor Python.
- **Testes:** `tests/python/test_admin.py` (+3) e `tests/python/test_chat_commands.py` (+5) cobrem identidade sem IP, nível 1..5, credenciais, conta/personagem errados, reset e nível 4/5. Suíte completa: **770 testes verdes**, `compileall` e `git diff --check` OK.

## Progresso — Comandos administrativos restantes (2026-12-25)

- **`server/session.py`:** handlers para `/area_users`, `/userid`, `/username`, `/usercode` (decimal e `0x`), `/localtime`, `/get_guid`, `/get_player_info`/`/get_info_player` (NPCs não-monstros e jogadores próximos com serial, nome e posição), `/disable_whisper`, `/enable_whisper`, `/couple`, `/party` (convite real via `PartyRegistry` + `pack_party_request`), `/TRADE>` (broadcast aos jogadores online), `/CLAN>` (membros online do clã) e `/camera_wave_off`/`/camera_wave_on` no conjunto de comandos executados no cliente. Corrigido `/GiveMeExp!` (parse gera `givemeexp`) e `/ShowMeTheExp!`, que antes chamava o handler sem argumento. Helpers `_online_players()` e `_format_player_record()` no formato `Account( .. ) Name( .. ) IP( .. ) Online( .. min )`.
- **`server/world_hub.py`:** `HubPlayer`/`register`/`players()` agora propagam `account`, `remote_ip` e `connect_time`; novo `whisper_disabled(serial)` consulta a sessão do alvo. `_handle_player_info` registra também a área inicial do jogador.
- **`server/session.py` (estado):** `SessionState.whisper_disabled` (limpo em `reset()`) e `_handle_whisper` responde `<nome> is not accepting whispers.` quando o alvo bloqueou sussurros.
- **Testes:** `tests/python/test_chat_commands_extra.py` (22 testes) cobre cada comando, aliases, fallbacks sem hub, convite de party, broadcast de trade/clã, bloqueio de whisper e reset. Suíte completa: **792 testes verdes**, `compileall`, `git diff --check` e `tests/e2e/admin.test.js` OK.
- **Docs:** `README.md` e help de `admin.js` (raiz e `[project]/src/web/admin.js`) já listam os comandos.

## Progresso — Monstros reais, escopo de área e grupos de rede ≤8 (2026-12-26)

- **Catálogo (`generate_world_json.py`):** agora resolve monstros/líderes pelo `MonsterCatalog` e usa `load_field_monsters(...).spawn_definitions()` (inclui líder e escoltas em anéis), grava atributos/modelos reais dos `.inf`, posições relativas (`fixed_position=False`) para monstros, posições absolutas `.spc` para NPCs e `global_scope=False` em todas as entradas de mapa. `world.json` regenerado: **10.114 entradas** (286 NPCs + 9.828 monstros/líderes/escoltas), 34 MB; `fore-1` tem 104 entradas (1 NPC `스텔라` + 103 monstros, incluindo 33 HOPY, 12 HOPY KID e 1 Zzangpy), sem modelos vazios.
- **Escopo de área (`server/world.py`):** `NpcDefinition.global_scope` (default `True`, roundtrip no JSON) distingue definições globais de entradas explícitas da área 0 (`fore-3`). `WorldState.ensure_catalog`/`forget_area` usam `WorldNpc.global_scope` e `PendingRespawn.global_scope`; `placed_definitions` e `spawn_definitions` marcam entradas de mapa com `global_scope=False`. `forget_area(0)` agora remove mapa 0 sem apagar definições globais.
- **Rede (`server/world.py`, `server/session.py`):** novo `pack_play_data_groups(..., limit=8)` fatia `PLAYDATAGROUP` em blocos de até 8 entidades (limite `RcvCnt < 8` do cliente em `netplay.cpp`). Login (`_handle_player_info`), troca de área, tick/respawn/spawner, admin spawn, shadow enter/exit e grupos de morte usam os pacotes fatiados; `pack_play_data_group` mantém a API antiga para testes/compatibilidade.
- **Testes:** novo `tests/python/test_generate_world_json.py` (2 testes: campos reais `fore-1` e arquivo ausente) e testes adicionados/ajustados em `test_server_world_inventory.py` (escopo área 0 vs global, roundtrip, chunking 17→8/8/1), `test_server_session.py` (login e troca de área com 10 NPCs → dois grupos 8+2), `test_admin_spawn.py` (20 spawns → 8+8+4), `test_field_catalog.py`, `test_field_monsters.py` (líder+escoltas: 13 no sintético e 124 no `mine-1` real). Suíte completa: **797 testes verdes**, `compileall` e `git diff --check` OK.

## Verificação — servidor C++ legado via Wine no Linux (2026-12-26)

- **Pergunta:** é possível subir a versão C++ (`[project]/dist/server/server.exe`) separadamente da versão Python?
- **Resposta:** sim. `server.exe` é PE32+ x86-64; com Wine 9.0 (prefixo 64-bit) sobe no Linux. Testado em sandbox `/tmp/opencode/pt-c-server` (cópia de `server.exe`/`SDL2.dll`/`server.ini`, symlinks para `char`/`Field`/`GameServer`/etc., `DataServer` próprio vazio, `WINEPREFIX=/tmp/opencode/wine-pt64`).
- **Sinais observados:** janela MFC `Hotuk GameServer [ PT_ENGLISH ]` (exige display X; não há Xvfb instalado); escuta `0.0.0.0:10007` (jogo) e `127.0.0.1:10017` (bridge WebSocket, responde 400 a HTTP comum); greeting de 32 bytes em 10007 (`20000000c0010180...`); logs em `ws_bridge.log`, `LogFile/12-26.log`, `LogDebug/Sod.log`. `missing_models.txt` só aponta `tmh-C03.ASE` do NPC LoneWanderer.
- **Login real:** cliente web (`serve.py` na 8080 + Chrome/Playwright) conectou, criou a conta de teste em `DataServer/userinfo/145/winecheck.dat` e `DataServer/password/winecheck.pw` do sandbox e chegou à tela `Select Server → WebPT`. RSS ~3,6 GB após carga; ~1,5 min para ficar pronto.
- **Atenção ao isolamento:** ambos os servidores usam por padrão `[project]/dist/server/DataServer` e o C++ usa portas fixas 10007/10017; para rodar junto, a versão Python deve usar `--data-root` próprio e `--game-port`/`--bridge-port`/`--site-port` alternativos. O C++ grava no diretório de trabalho e, ao carregar, reescreveu 5 `.inx` em `char/monster/` (Kelvezu, Lena, Minegolem, Tulla, Marionette: 67 KB → 95 KB); por isso um ambiente C++ separado deve ter cópia real (não symlinks) dos assets. Os 5 `.inx` foram restaurados via `git checkout`; processos de teste encerrados e portas liberadas.
- **Artefatos:** `/tmp/opencode/pt-c-server/` (sandbox, logs, `shots/03-after-login.png`) e `/tmp/opencode/wine-pt64/` (prefixo Wine). Nenhum código do projeto alterado. Próximo passo possível: script `tools/run_c_server_wine.sh` para subir o C++ isolado com cópia/reflink dos assets.

## Progresso — script de subida isolada do C++ via Wine (2026-12-26)

- **`tools/run_c_server_wine.sh`:** sobe o servidor C++ legado via Wine em runtime isolado (`./.c-server/` por padrão; `DataServer` próprio + prefixo Wine próprio), com cópia real dos assets (`cp -a --reflink=auto`, nunca symlink, pois o C++ reescreve `.inx`), e sobe o cliente web local (`serve.py`) apontando para ele. Portas fixas do C++: 10007 (jogo) e 10017 (bridge nativo); o script recusa se estiverem ocupadas. Opções: `--runtime-dir`, `--wineprefix`, `--source`, `--site-port` (8080 padrão), `--no-web`, `--refresh-assets`, `--prepare-only`, `--stop`, `--help`. Trata `DISPLAY` ausente com `xvfb-run` (ou erro claro), espera as duas portas abrirem (timeout 180 s via `PT_C_SERVER_READY_TIMEOUT`), grava PIDs no runtime e encerra tudo em `INT`/`TERM`/`EXIT` (inclusive `wineserver -k` no prefixo).
- **Web separada:** sim — o cliente web é servido por `serve.py` em processo próprio (`http://127.0.0.1:8080/`), com bridge `/ws.ashx` para 10007, sem envolver `start.py`/servidor Python. `--no-web` sobe só o C++.
- **Testes:** `tests/python/test_run_c_server_wine.py` (10 testes: ajuda/opções inválidas, preparo isolado sem copiar `DataServer`, preservação de dados e `--refresh-assets`, fonte/arquivo obrigatório ausentes, conflito de porta 10007 e ciclo iniciar/SIGTERM/limpeza com stub de Wine). Suíte dirigida verde (10/10); `bash -n`, `compileall` e `git diff --check` OK.
- **Higiene:** `/.c-server/` no `.gitignore`; seção curta no `README.md`; sem alterações no servidor Python.

## Progresso — `smCHAR_INFO` completo dos NPCs fixos do `.spc` (2026-12-26)

- **`server/field_info.py`:** `FixedNpc.char_info` recebe os 464 bytes de `smCHAR_INFO` do registro `.spc` (`record[8:472]`), além de nome/modelo/script/serial/posição/ângulo/estado já lidos; `FIXED_NPC_CHAR_INFO_SIZE` documenta o bloco.
- **`server/world.py`:** `NpcDefinition.char_info` preserva o template binário; `to_dict`/`from_dict` transportam em `char_info_base64` (omitido quando vazio; valida base64 e exatamente 464 bytes); `_char_info_bytes` parte do template e sobrescreve apenas nome/modelos/`object_serial`/estado/som/job/nível/vida/mana/stamina, mantendo `ModelNameCode2`, atributos e campos reservados no pacote `PLAYERINFO`/`GETPLAYERINFO`.
- **`server/field_catalog.py`:** `merge_fixed_npc` propaga `char_info` tanto no fallback sem script quanto quando o `.npc` fornece nome/loja/armazém; `placed_definitions` mantém o template no catálogo da área.
- **Catálogo:** `world.json` regenerado com **8.158 entradas**, 286 NPCs fixos com `char_info_base64` (arquivo ~28,8 MB); os demais continuam sintéticos.
- **Testes:** `test_field_info.py` valida os bytes de `smCHAR_INFO` em registro sintético e no `village-2` real (campo Strength/ModelNameCode2/job/nível); `test_field_catalog.py` valida propagação do template; `test_server_world_inventory.py::test_npc_char_info_template_is_preserved_in_packets_and_json` valida preservação no `pack_npc_player_info`, roundtrip JSON e rejeição de base64/tamanho inválidos. Suíte completa **883 testes verdes** (2 skip), `compileall`, `node --check api-client/app.js` e `git diff --check` OK; nenhum processo de teste restante.

## Progresso — buffs por tempo de combate, pausa na cidade/5 min e Play/Pause (2026-12-26)

- **Regras (`server/premium_buffs.py`):** `COMBAT_PAUSE_SECONDS = 300`, `combat_window_open`, `pause_reason` (`expired`/`manual`/`city`/`no_combat`/`idle`) e `buff_status_payload` (remaining, running, paused_reason, manual_paused, helper/tier/EXP/drop/HP/MP/absorção). O tempo do buff agora é **tempo ativo de combate em campo**: não corre offline, não corre na cidade (área sem monstros no catálogo de campo), começa no primeiro acerto em monstro, continua enquanto ataca e por até 5 minutos após o último acerto; ao parar, pausa sem consumir o restante até o próximo acerto.
- **Sessão (`server/session.py`):** `SessionState` trocou o relógio absoluto por `beginner_buff_remaining`/`xmas_hat_remaining`, flags `running`, `manual_pause`, `premium_last_sync`, `last_monster_hit_time`; `_sync_premium_buffs` desconta apenas intervalos elegíveis (limitados a `último_acerto + 5 min`) e recalcula `running`; `_is_city_area` considera cidade a área sem definição de monstro no catálogo; `_handle_attack_damage` registra o acerto em monstro (`_register_monster_hit`) e devolve pacote de resync ao retomar; `_handle_position` reavalia ao trocar de área; `_load_premium_buffs` restaura `remaining` usando `SaveTime` como referência (offline não desconta), e `_persist_premium_state` grava `now + remaining` + `SaveTime=now`; `_handle_record_data` reimpõe os campos. Bônus de EXP/drop continuam valendo enquanto `remaining > 0`, pausados ou não.
- **API (`server/api.py`):** `GET /api/characters/{name}/buffs` (online via sessão sincronizada; offline lê o record e marca `paused_reason=offline`), incluído também no agregado `/api/characters/{name}`; `POST /api/characters/{name}/buffs/{beginner|xmas}/{play|pause}` pausa/retoma manualmente o buff de jogador online, envia pacote de estado e persiste (409 se offline, 400 para kind/ação inválidos).
- **HTML (`api-client/`):** novo card **Buffs de combate — play / pause** com caixas separadas para bênção de iniciante e chapéu de natal, tempo restante/estado/motivo, bônus e botões **▶ Play** / **⏸ Pause** por buff + **Atualizar buffs**; mostra aviso automático quando está na cidade, em campo, pausado por 5 min ou offline. Estilos `.buff-grid`/`.buff-box` em `styles.css`.
- **Testes:** `tests/python/test_premium_buffs.py` cresceu para 19 testes (regras de janela/pausa, payload, progressão day/streak, record offsets, timer só após acerto, pausa na cidade, pausa após 5 min sem atacar, pausa offline via `SaveTime`, Play/Pause manual e API). Suíte completa **882 testes verdes** (2 skip), `compileall`, `node --check api-client/app.js` e `git diff --check` OK. E2E Playwright de regressão (`skills_potion_social`) passou sem erros de página (só o 409 esperado de cooldown); processos de teste encerrados.

## Progresso — bênção de iniciante, chapéu de Natal e layout real de `sGAME_SAVE_INFO` (2026-12-26)

- **Layout do record (`server/protocol.py`):** corrigido `SAVE_SKILL5_OFFSET` de `save+392` para `save+376` (layout real 32-bit de `sGAME_SAVE_INFO`: 512 B; conferido por struct C/ctypes); adicionados `SAVE_BEGINNER_BUFF_OFFSET = save+392` (5 DWORDs: Time/Info/HpMp/Absorb/Day) e `SAVE_XMAS_HAT_OFFSET = save+412` (4 DWORDs: Time/Info/HpMp/Absorb), `RecordPremiumBuffs`, `parse_record_premium_buffs`, `write_record_premium_buffs`, `SM_TRANSCODE_BEGINNER_BUFF` (`0x50326014`), `SM_TRANSCODE_XMAS_HAT` (`0x50326015`) e `premium_buffs=` em `build_record`. Testes de offset, roundtrip e erros de tamanho.
- **Regras (`server/premium_buffs.py`):** faixas de nível 1-20/21-40/41-60/61-80/81-100/101-150/151-200 (Pria/Stonia/Tairee), tiers kind/grand/divine (60/120/180 min; EXP +50/75/100%; drop +30%; HP/MP/absorção por faixa), dia local seguro para DST (`local_day`), streak diária (mesmo dia recusa, dia seguinte sobe até 3, dia pulado reinicia), `gm_beginner_day_word`, bênção do chapéu de Natal (24 h, tier kind, nível limitado a 1..200), codificação/decodificação de `Info/HpMp/Absorb`, bônus acumulados de EXP/drop e valores do pacote (`buff_command_values`). 14 testes novos em `tests/python/test_premium_buffs.py`.
- **NPCs (`server/npc_info.py`, `server/world.py`):** `NpcDefinition.event_code` lido de `*이벤트코드` nos scripts `.npc`/`.inf`, preservado no `to_dict`/`from_dict` e no `world.json` regenerado (**8.158 entradas**, 18 NPCs com `event_code`; os 9 `Teacher01-03`/`도우미` com 121).
- **Sessão (`server/session.py`):**
  - `_load_premium_buffs` carrega bônus ativos e `beginner_buff_day` do record no `GETRECORDDATA`; `_handle_record_data` reimpõe os campos do servidor no record antes de salvar (cliente não sobrescreve); `_persist_premium_state` grava bônus/dia (e opcionalmente itens/peso) no record em disco.
  - Ataque em NPC não-monstro (`_handle_attack_damage`) agora trata interação por ataque com throttle de 1,5 s (`last_npc_interact_time`): evento 121 concede a bênção diária via `_beginner_buff_visit`, envia `SM_TRANSCODE_BEGINNER_BUFF` + mensagem whisper do NPC e persistência; nível >200/não-helper recebem as mensagens legadas.
  - `/BeginnerBuff [days|off]` (nível 1+) e `/XmasHat` (adiciona `SP170` ao record/bag, peso e persistência); usar o chapéu pelo caminho `THROWITEM` com `PotionCount=100` consome o item, concede a bênção de 24 h e envia `SM_TRANSCODE_XMAS_HAT` + whisper (aceita o código do catálogo Python `0x08014600` e o alias legado `0x08015600`).
  - Bônus em combate: EXP de monstro aplica `+ExpUp%` por destinatário (`_award_monster_exp`, soma bênção + chapéu); drop ganha rolagem extra com chance `DropUp%` (`_bonus_drop_roll`); com `*ENABLE_CHRISTMAS` o chapéu pode cair no chão (0,2%, `_drop_santa_hat`).
- **Validação:** suíte completa **877 testes verdes** (2 skip), `compileall`, `node --check api-client/app.js` e `git diff --check` OK; nenhum processo de teste restante. E2E de browser não reexecutado nesta fatia (mudanças de protocolo/record cobertas por testes de sessão e regras).

## Progresso — aliases coreanos, comandos de party por chat e runtime de admin/limites (2026-12-26)

- **Aliases coreanos (`server/session.py`):** mapa `_CHAT_COMMAND_ALIASES` aplicado antes do despacho de `/`/`//` cobre `/귓말거부`→`/disable_whisper`, `/귓말허용`→`/enable_whisper`, `/빌링아이템초기화`→`/init_premiumitem`, `/성능설정` e `/특화설정`→`/specific`, `/에이징내맘대로`→`/AgingSetting`, `/내경험치내놔!`→`/GiveMeExp!`, `/코드정보`→`/usercode`, `/계정정보`→`/userid`, `/이름정보`→`/username`, `/접근`→`/near`, `/호출`→`/call`, `/위치`→`/where` e `/소켓`→`/user`. O comando `/AgingSetting` agora devolve `Aged item: <item code> grade=<grade> class=<class>` usando os três argumentos do C++.
- **Party por chat (`server/session.py`):** `//동료 <name>` (alias de `/party`), `//동료정보`, `//동료탈퇴`, `//동료추방 <name>`, `//동료해산` e `//동료이임 <name>` usam o `PartyRegistry`/`WorldHub` e enviam os mesmos `PARTY_UPDATE`/`PARTY_PLAYUPDATE`/`PARTY_RELEASE`; validações de líder/online/estado retornam mensagens claras e o convite foi extraído para `_invite_party_by_name`.
- **Runtime de administração (`server/session.py`, `server/config.py`, `server/app.py`):**
  - `GameProtocol` aceita `server=` opcional e `PristonServer` passa `self`; `/접속제한인원 [n]` consulta/atualiza `server.max_users` (nível 2+, fallback para `config.max_users` sem servidor) e `/status`/API refletem o novo limite.
  - `ServerConfig.client_checksums` guarda lista runtime de até 32 códigos (`/접속가능코드 [code]`, sem argumento limpa); `GameProtocol._client_check_allowed` libera admins e registra `LOG.warning` de checksum rejeitado em `PROCESSINFO` e `GETRECORDDATA` (advisory, como o `ClientCheckOut` desligado do C++).
  - `SessionState.admin_grant_level` (zerado em `reset()`) é aplicado por `_admin_level`; `/권한부여 <name>` copia o nível do admin para o estado do jogador online e notifica o alvo (2+).
- **Testes:** `test_chat_commands_extra.py` ganhou `test_korean_gm_aliases`, `test_party_chat_commands` e `test_connection_limit_client_codes_and_grant_admin` (aliases, nível negado, convite/aceite/transferência/expulsão/saída/disband, pacotes de release/update, limite, lista de códigos/checagem no `PROCESSINFO`, grant/reset de admin, 400/409); `test_server_app.py::test_chat_commands_update_runtime_server_limits_and_codes` valida via TCP real que os comandos alteram `PristonServer.max_users` e `ServerConfig.client_checksums`; `test_server_config.py` cobre o default da nova lista. Suíte completa **863 testes verdes** (2 skip), `compileall`, `node --check` e `git diff --check` OK.

## Progresso — poções/vitais, skills e party/troca ao vivo pela API e HTML (2026-12-26)

- **Uso de poções (`server/api.py`, `server/world_hub.py`):** novo `POST /api/characters/{name}/items/use` (`{item_index}` ou `{item_code}`) consome uma poção do record (categoria `potion` + `OpenItem` com restauração), reescreve o bloco de itens via `replace_record_items`, aplica `life_restore`/`mana_restore`/`stamina_restore` limitado ao máximo, desconta peso (1 por poção no record), grava `save_time` e retorna `item.remaining`, `restored` e `vitals`. Novo `WorldHub.sync_character_vitals` espelha vida/mana/stamina/peso no `char_info` e no `state` da conexão online, registra evento `life` no observador e o handler envia aviso de relog ao cliente 3D (`live_synced`). `_character_sheet` agora expõe `life_restore`/`mana_restore`/`stamina_restore`/`usable` por item. Testes: `test_server_api.py::test_item_use_potion_restores_vitals_and_syncs_online` (restauração/limite, consumo por índice e código, peso, sync online, erros 400/404) e `test_server_world_hub.py::test_sync_character_vitals_updates_live_state_and_observer` (campos, observer, clamp e jogador ausente).
- **Skills (`server/api.py`, `server/skill_ledger.py`):** novo `SkillLedger.top_up_level_budget(level, level_quest_log)` credita o orçamento legado regular `(level-8)//2 + quest_skill_points` e elite `(level-58)//2` sem revogar pontos concedidos manualmente (teste `test_skills.py::SkillBudgetTests`). `POST /api/characters/{name}/skills/learn` `{code}` valida skill/nível/max rank/pontos, aprende ou sobe rank e persiste em `SkillLedgerStore`. `POST /api/characters/{name}/skills/use` `{code[, target_serial, base_damage, now]}` exige skill aprendida, aplica cooldown (`409` com segundos restantes sem consumir cooldown em alvo inválido), calcula dano `round(base * damage_multiplier)`, usa `WorldState.damage_monster`, transmite `MOTION_STATE_DEAD` na morte e salva `last_used_epoch`; sem alvo só registra o uso/cooldown. Teste `test_server_api.py::test_skill_learn_and_use_with_combat_and_cooldown` cobre aprendizagem/rank, falta de pontos, nível insuficiente, cooldown, alvo inválido, morte e uso sem alvo.
- **Party/troca ao vivo (`server/api.py`):** novas rotas `POST /api/parties/invite|accept|leave|kick|transfer|chat` e `POST /api/trades/request|accept|confirm|cancel`. Elas operam sobre jogadores online (`_require_online`) com `PartyRegistry`/`TradeRegistry`, enviam os mesmos pacotes do protocolo (`PARTY_REQUEST`, `PARTY_UPDATE` + `PARTY_PLAYUPDATE`, `PARTY_RELEASE`, whisper `dw_ip=4`, `SM_TRANSCODE_TRADE_REQUST` com flags 0/1/2/3), registram eventos `party`/`trade`/`chat` no observador e retornam snapshots/erros 400/404/409 (inclui cancelar pedido pendente pelo alvo ou remetente). Testes: `test_party_live_actions_broadcast_packets` e `test_trade_live_actions_relay_packets`.
- **HTML (`api-client/index.html`, `app.js`):** tabela de inventário ganhou coluna **Ação** com botão **Usar** para poções utilizáveis (mostra `restored`, atualiza barras/HP e ficha); seção de combate ganhou **Usar poção**; card de habilidades ganhou select **Aprender / subir skill** + **Aprender skill** com SP/rank; ataque com skill selecionada agora chama `/skills/use` (mostra cooldown e desliga auto ataque em erro de skill/cooldown). Novo card **5. Party e troca (jogadores online)** com selects A/B, botões de convite/aceite/saída/expulsão/transferência/chat de party e pedido/aceite/confirmação/cancelamento de troca, exibindo snapshots de `/parties` e `/trades` e registrando no preview (`party`/`trade`).
- **Validação:** suíte completa **859 testes verdes** (2 skip), `python3 -m compileall -q server tests/python`, `node --check api-client/app.js` e `git diff --check` OK; nenhum processo de teste restante.
- **E2E Playwright (2026-12-26):** `start.py` isolado com `world.json` real + dois jogadores TCP (`Alpha`/`Bravo`): entrou com `PotHero` (nível 20, vida 20/100, mana 10/50, stamina 40/100, 2 `Mini Life Potion`), usou poção pela linha do inventário (`20→80`, restam 1) e pelo botão **Usar poção** (`80→100`, restam 0, inventário vazio); aprendeu `Power Strike` (`restam 3 SP`) e usou a skill em `Buma` (75 de dano, cooldown 5s, segundo clique retornou 409 esperado e desligou o auto ataque); com os dois jogadores online executou convite/aceite/transferência/chat de party e pedido/aceite/confirmação/cancelamento de troca pelo card social; sem `pageerror` e apenas o 409 esperado de cooldown no console; screenshot em `/tmp/opencode/api-client-e2e/skills_potion_social.png`. Processos de teste encerrados.

## Progresso — venda na loja e baú/armazém pela API e HTML (2026-12-26)

- **Record mutável (`server/protocol.py`):** novo `replace_record_items(data, items)` reescreve o bloco de itens no mesmo formato/comprime (zera o bloco antigo, recompõe com `append_record_item`), valida contagem/tamanho e é exportado; usado por venda e baú. Teste `test_replace_record_items_roundtrip_and_errors`.
- **Baú (`server/warehouse.py`):** novos `find_free_warehouse_slot`, `add_warehouse_item` (slot 788 B: flag/head/checksum/code/name/weight/price), `remove_warehouse_item` e `set_warehouse_money`; `test_mutate_warehouse_helpers` cobre slot livre/cheio, roundtrip, remoção, dinheiro e erros.
- **API (`server/api.py`):**
  - `POST /api/characters/{name}/shop/sell` `{serial,item_code[,item_index]}`: valida mercador, bloqueia poção/quest/money como o servidor C++/sessão, remove um item do record, credita `sell_price(price,0,0)` (`preço//4`), atualiza peso/dinheiro e sincroniza o jogador online (`live_synced` + aviso de relog).
  - `GET /api/world/npcs/{serial}/warehouse?character=`, `POST /api/characters/{name}/warehouse/deposit` `{serial,item_index}`, `/withdraw` `{serial,slot_index}` e `/money` `{serial,action,amount}`: exigem NPC com `warehouse`, respeitam peso máximo/espaço/limite de dinheiro (`CURRENCY_UNIT`), gravam record + `DataServer/warehouse` com rollback em falha de escrita, sincronizam dinheiro/peso online e avisam o cliente 3D para relogar; retornam o baú atualizado (`money`, `items`).
- **HTML (`api-client/`):** seção de loja ganhou select de itens vendáveis + botão **Vender item selecionado**; NPC de armazém abre seção **Baú / Armazém** com saldo/itens, select de depósito, select de retirada e campo de ouro com **Depositar ouro**/**Retirar ouro**; todas as ações recarregam ficha/inventário e reabrem o modal com mensagem de sucesso/erro.
- **Testes:** `test_server_api.py::test_shop_sell_and_warehouse_operations` (compra→venda Stone Axe 60→15, bloqueio de poção, depósito/retirada de item e ouro com saldo/erros, sync online, 400/404), `test_server_protocol.py` e `test_server_warehouse.py` acima; suíte completa **853 testes verdes** (2 skip), `node --check api-client/app.js`, `compileall` e `git diff --check` OK.
- **E2E Playwright (2026-12-26):** `village-2` real: comprou Stone Axe, abriu o modal de `창고지기 아렌트`, depositou o item e 100 gold, retirou o ouro e o item, foi até `대장장이 거스` e vendeu o Stone Axe por 15 gold (saldo/modal/log corretos), sem erros de console; screenshot em `/tmp/opencode/api-client-e2e/warehouse.png`. Processos de teste encerrados.

## Progresso — auto ataque, sync HTML ↔ jogo online e refresh leve do mundo (2026-12-26)

- **Auto ataque (`api-client/`):** checkbox `autoAttackCheck` na seção Combate; liga um timer de 800 ms que chama o mesmo `POST /api/world/damage` com o alvo/skill selecionados, ignora ataques concorrentes (`inFlight`), troca automaticamente para o próximo monstro do mapa após matar e desliga/desmarca o checkbox quando não há mais monstros ou o personagem não está logado. Log de combate mostra cada golpe/contra-ataque simulado.
- **Sync ao vivo (`server/world_hub.py` + `server/api.py`):** `WorldHub.sync_character_stats` atualiza `char_info` (atributos/StatePoint em offsets do `smCHAR_INFO`) e `state.character_stats` de conexões online com o mesmo nome; `sync_character_money_weight` atualiza dinheiro/peso no `char_info` e na sessão; ambos registram evento de preview (`status`/`inventory`). `status/allocate` e `shop/buy` chamam o sync e enviam aviso por chat ao cliente online (`[API] ... relogue ...`), retornando `live_synced`. `/api/characters/{name}` agora expõe `status.online` e `status.live` (serial/área/posição/HP). A ficha HTML recarrega o perfil a cada 5 s (comparando snapshot) para refletir saves do cliente 3D.
- **Ataque refletido no 3D:** quando `POST /api/world/damage` mata um monstro, `_world_damage` envia `PLAYDATAGROUP` com `MOTION_STATE_DEAD` (`pack_play_data_entries`) para os jogadores da área via `WorldHub.broadcast_near(..., area=...)` (novo filtro opcional de área) e faz flush imediato, refletindo a morte/remoção no cliente wasm.
- **Refresh leve:** `GET /api/world/npcs` agora devolve também `pending_respawns`; o cliente HTML carrega o catálogo uma vez via `/world/catalog` e usa `/world/npcs` (sem os 8.158 itens do catálogo) nos refreshes de 5 s, ataques e auto ataque, deixando o combate responsivo.
- **Testes:** `test_server_api.py` atualizado com sync de status/loja em jogador online (char_info/sessão/chat) e broadcast de morte no writer do jogador da área; `test_server_api.py` 24 testes. Suíte completa **850 testes verdes** (2 skip), `node --check api-client/app.js`, `compileall` e `git diff --check` OK.
- **E2E Playwright (2026-12-26):** auto ataque marcado matou `MiniG` (HP 75→0), seguiu automaticamente para o próximo `MiniG` (HP 62) e continuou com o checkbox ligado; modal de loja/quest e status +5 Força (99→94) continuaram passando; sem erros de console (fora o 503 esperado do comando admin sem credenciais). Processos de teste encerrados.

## Progresso — admin preview/observador em tempo real (2026-12-26)

- **Observação no `WorldHub` (`server/world_hub.py`):** buffer circular de eventos (4000) e trilhas por serial (600 pontos, 256 jogadores) com seq/timestamp; registra `enter`/`leave` em `register`/`unregister`, `move`/`area` em `update_position`, `life` em `update_life` e ações `chat`/`command` via `observe_action` (chamado de `GameProtocol._handle_chat_message` para todo chat/comando recebido). `observer_events(after, limit, serial, account, types)` faz polling incremental e `observer_trail(serial, limit)` devolve a rota; `players()` agora inclui `angle`, `state`, `level`, `job_code`, `life`/`life_max` (decodificados do `char_info`). Nada disso altera o estado do jogo.
- **API (`server/api.py`):** `GET /api/preview/players`, `GET /api/preview/players/{serial}` (detalhe + trilha), `GET /api/preview/events?after=&limit=&serial=&account=&type=` e `GET /api/preview/trail/{serial}?limit=`; validações de faixa/parâmetros (400) e 404 para serial inexistente.
- **Cliente HTML (`api-client/`):** novo card **Admin preview — acompanhar personagem em tempo real** com select de jogadores online (atualizado a cada segundo), canvas próprio com área/posição/trilha do jogador selecionado (sem interferir no mapa principal), log incremental do personagem/conta (entrar/sair/mover/área/vida/chat/comando) com filtro “jogador selecionado” ou “todos”, e campos/ações para enviar mensagem ao jogador e comando GM pelo admin (`admin_client.json`/`PT_ADMIN_*`).
- **Testes:** `test_server_api.py::test_preview_observer_tracks_players_trail_and_events` (jogador enriquecido, trilha, eventos, filtros serial/account/type, after/limit inválidos, 404) e asserção do hook de chat em `test_server_world_hub.py::test_two_players_see_each_other_and_share_chat`. Suíte completa **850 testes verdes** (2 skip), `node --check api-client/app.js`, `compileall` e `git diff --check` OK.
- **E2E Playwright (2026-12-26):** servidor real + cliente TCP fake (`PrevHero`, conta `prevacc`, área 3) movendo-se em loop: a página listou o jogador, atualizou canvas/trilha (13 pontos) e log com `MOVEU`/`CMD`, enviou mensagem e tentou comando GM (erro esperado sem `admin_client.json`), sem erros de página; screenshot em `/tmp/opencode/api-client-e2e/preview.png`. Processos de teste encerrados.

## Progresso — modal de NPC (loja/quest), status do personagem e compra real (2026-12-26)

- **Status do personagem (`server/protocol.py`):** novo offset `CHAR_STATE_POINT_OFFSET = RECORD_CHAR_INFO_OFFSET + 336`; `RecordHeader.state_point` (parse/build/roundtrip), `quest_state_points(level, level_quest_log)` (bits 1/4/8/64/128 como `GetStatePoint_LevelQuest` do C++), `state_point_budget(level, log)` = `99 + (level-1)*5 + bônus de quest` e `STATE_POINT_BASE/PER_LEVEL`.
- **API (`server/api.py`):** `GET /api/characters/{name}/status` (nível, job, orçamento, total usado, pontos livres, atributos, vitais, peso, dinheiro, skills) e `POST /api/characters/{name}/status/allocate` (`{"attribute":"strength","points":N}` ou chaves diretas) validando pontos livres e gravando atributos + `state_point` no record; `status` incluído no agregado do personagem. `PristonServer.item_requirements` compartilhado para OpenItem.
- **Loja/quests (`server/api.py`):** `GET /api/world/npcs/{serial}/shop` lê `shop_items` + `ItemRequirementCatalog` (nome, preço, peso, requisitos, restaurações); `POST /api/characters/{name}/shop/buy` valida merchant/item, categoria/quantidade, requisitos (nível/classe/atributos), espaço de poções, dinheiro e peso, cria `ItemInfo` selado (`item_info_from_requirement`), anexa `RecordItem` via `append_record_item`, desconta dinheiro/soma peso no record e salva. `GET /api/world/npcs/{serial}/quests?character=` lista ofertas/ativas via `QuestLog`; `POST /api/characters/{name}/quests/accept` e `/abandon` persistem em `save_quest_state`. Personagem starter (`starter: true`) agora nasce com vitais/peso/espaço/dinheiro iniciais (`life 100`, `mana 50`, `stamina 100`, `weight_max 1000`, `money 10000`, `potion_space 10`, `state_point 99`).
- **Cliente HTML (`api-client/`):** painel de status com pontos disponíveis/orçamento/bônus de quest, select de atributo + quantidade + botão **Adicionar status**; modal de NPC aberto ao chegar a ≤ 4096 u de um NPC (e botão **Interagir com NPC próximo**): seção de quests com descrição/recompensa e botões **Aceitar quest**/**Recusar** (aceite persiste e mostra "em andamento"; recusa fecha o modal) e seção de loja com select de itens (preço/peso/requisitos), quantidade e **Comprar** (compra real, atualiza ficha/inventário/saldo); aviso de armazém quando o NPC é bau. Estilos do modal em `styles.css`.
- **Testes:** `test_server_protocol.py::test_record_state_point_and_budget`; `test_server_api.py::test_character_status_and_allocate` e `test_npc_shop_purchase_and_quest_offer` (status/allocate, loja/compra/erros, ofertas/aceite/abandono/erros). Suíte completa **849 testes verdes** (2 skip), `node --check api-client/app.js`, `compileall` e `git diff --check` OK.
- **E2E Playwright (2026-12-26):** em `/app/` com `world.json` real: adicionou +5 Força (99→94 pontos), andou até `대장장이 거스` em `village-2` (modal abriu sozinho), comprou 1 `Stone Axe` (10.000→9.940 gold, item no inventário), spawnou `Guard` e ao chegar abriu a oferta `[1] A Word with Derik`, recusou (modal fechou), reabriu por **Interagir com NPC próximo**, aceitou e o estado persistiu (`active: [1]`), sem erros de console; screenshot em `/tmp/opencode/api-client-e2e/modal.png`. Processos de teste encerrados.

## Progresso — cliente HTML simples da API (`/app/`) e extensões da API (2026-12-26)

- **Extensões da API (`server/api.py`, `server/storage.py`):** novas rotas `GET /api/world/maps` (nome do mapa via `field_map`, contagens de catálogo/ao vivo e centro/limites), `POST /api/world/activate` (`WorldState.ensure_catalog(position, area=...)` como a entrada do jogador no mapa), `GET /api/skills` (`SKILL_REGISTRY` com multiplicador/nível/custo/cooldown) e `GET /api/characters/{name}/sheet` (cabeçalho do record via `parse_record_header`, inventário via `parse_record_items`, skills do record via `parse_record_skills`); `sheet` também entra no agregado `/api/characters/{name}` e `POST /api/accounts/{id}/characters` aceita `{"starter": true}` para gravar um record mínimo e o personagem aparecer na lista; `GameStorage.load_named_record(name)` público.
- **Cliente HTML independente (`api-client/index.html`, `styles.css`, `app.js`):** página sem build e sem dependências externas, servida pelo monitor em `http://127.0.0.1:8088/app/` (mesma origem do proxy `/api/game/`, CSP `self`), consumindo a API para: conta/personagem (selects, criar/excluir/entrar), mapa (select de áreas, ativar catálogo, canvas 2D com você/NPCs/monstros/rota, clique para andar, WASD/setas, leitura X/Y/Z), destino (select com distância, tempo estimado pela velocidade selecionada, rota em até 20 pontos), combate (select de monstros, barras de HP do inimigo/jogador, select de skills, dano real via `/world/damage`, contra-ataque simulado, respawn/log) e administração (spawn select/coordenadas, despawn, tick, respawn); ficha com record/inventário/peso/espaço de poções, baú com itens/dinheiro, moeda/prestígio/quests/skills/force-orb e tabela de entidades do mapa. Atualiza status/world periodicamente.
- **Monitor (`server/monitor.py`):** serve os três arquivos em `/app/` (allowlist e caminhos fixos, `Cache-Control: no-store`, CSP), `204` para `/app/favicon.ico`; proxy `/api/game/` já cobre os novos métodos/rotas.
- **Atalho no dashboard (`server/monitor_ui.py`):** novo botão/atalho **Abrir HTML** (`id="open-api-ui"`, `href="/app/"`, `target="_blank"`) ao lado de **Abrir jogo**; `tests/e2e/monitor.test.js` valida href/target/texto e `test_server_monitor.py` valida o HTML/rota. Paridade registrada: HTML e 3D compartilham o mesmo backend; o que for corrigido/testado em um deve ser refletido no outro quando aplicável.
- **Testes:** `test_server_api.py` ganhou `test_world_maps_skills_and_character_sheet` e `test_world_tick_activate_and_clear` (21 testes), `test_server_monitor.py` valida `/app/`, assets, CSP e 404 de traversal; suíte completa **846 testes verdes** (2 skip), `node --check api-client/app.js`, `compileall` e `git diff --check` OK.
- **E2E visual Playwright (2026-12-26):** `start.py` isolado com `DataServer/world.json` real, Chrome headless em `/app/`: criou conta `uiuser` e personagem `UiHero` (starter), entrou (ficha/record carregados), selecionou mapa `fore-1` (82 entidades ativadas: 1 NPC + 81 monstros), calculou rota de 840.954 u em 20 pontos com tempo estimado, caminhou até o NPC (X/Y/Z atualizados), spawnou `Mushroom Ghost` em (100, 200), usou `Slash` até matar `MiniG` (log de combate/HP) sem erros de console; screenshot em `/tmp/opencode/api-client-e2e/ui.png`. Processos de teste encerrados.

## Progresso — API HTTP local completa (2026-12-26)

- **Nova `server/api.py` (`GameApi`):** servidor HTTP/1.1 JSON assíncrono dentro do processo do jogo (`PristonServer`), limitado a `127.0.0.1`, com cabeçalho máximo 64 KB, corpo JSON máximo 1 MB, `Content-Type: application/json` obrigatório em `POST/PUT/DELETE` com corpo, erros `{ok:false,error}` e `Authorization: Bearer <token>` em todas as rotas exceto `GET /api/health`. Token vem de `--api-token`, `PT_API_TOKEN` ou `DataServer/api_token` (gerado com permissão 0600); `python -m server --api-port` só liga a API quando pedido.
- **Rotas (quase tudo):** status/config, mundo (catálogo, NPCs/monstros, respawns pendentes, spawn por nome/índice/definição, despawn, dano/morte, respawn, tick, clear), jogadores (lista/detalhe/mensagem/kick/broadcast), itens no chão, snapshots de party/trade/clã, contas e personagens (listar/criar/apagar, record base64 GET/PUT), perfil agregado do personagem (resumo, moeda, armazém, quests, prestígio, force orb, skills), auditorias JSONL (`drops/recovery/movement/rates`), ledgers em memória (`drops/recovery/force-orbs`) e admin (policy + comando GM via `admin_client` em thread).
- **`server/app.py`:** `PristonServer` aceita `api_host`/`api_port`/`api_token`, inicia a API no `start()` (limpa TCP/bridge se falhar), expõe `api_bound_port`/`is_api_serving` e encerra no `close()`. `server/__main__.py` ganhou `--api-host`, `--api-port`, `--api-token` e `resolve_api_token(...)` (claro > env > arquivo > geração 0600); sem `--api-port` o kwargs antigo é preservado.
- **`server/monitor.py`:** `DEFAULT_API_PORT = 10018`; `build_process_specs` passa `--api-port` + `PT_API_TOKEN` ao servidor; conflitos de porta incluem a API; novo proxy `/api/game/...` → `http://127.0.0.1:<api-port>/api/...` (GET/POST/PUT/DELETE, preserva query, repassa Bearer token, valida Origin/JSON, `503` se não configurado, `502` se API indisponível), com `--api-port 0` para desligar.
- **Estados/auxiliares públicos:** `WorldState.pending_respawns()`, `GameStorage.load_account/list_accounts/character_summary`, `ForceOrbLedger.active_orbs()`.
- **Testes:** novo `tests/python/test_server_api.py` (20 testes: auth/401, health público, status/config, spawn por nome/índice/definição e erros, dano/morte/respawn/despawn, tick/clear, jogadores/mensagem/kick/broadcast, chão, party/trade/clã, contas/personagens CRUD, record GET/PUT, perfil agregado, auditorias/ledgers, admin 503/200/502, erros HTTP 404/405/413/415/400, token e parser, auxiliares); `test_server_monitor.py` atualizado (+1 teste de proxy com stub HTTP e integração `start.py` com porta de API livre, `/api/game/health`, `/api/game/status`, `/api/game/accounts` e liberação da porta). Suíte completa: **845 testes verdes** (2 skip), `compileall` e `git diff --check` OK.
- **Documentação:** `README.md` ganhou a seção “Local HTTP JSON API” com autenticação, rotas e exemplos; `tools/nvidia_api.py` segue como helper apenas de desenvolvimento (uso permitido dentro do limite gratuito).

## Progresso — cliente web x nativo, `.spp`/altura real e visibilidade de NPCs/monstros (2026-12-26)

- **Causa raiz da invisibilidade no cliente web + servidor Python:**
  - `character.cpp::smCHAR::Draw` mantém autoplayers (`ActionPattern==99`) só enquanto recebe `PLAYDATAGROUP` em menos de `DISPLAY_TRANS_TIME_OVER` (7000 ms). O C++ renova isso todo ciclo com `srAutoPlayMain()` → `srAutoTransPlay()` → `srTransPlayData()`.
  - O Python só enviava `PLAYDATAGROUP` no login/troca de área/spawn/movimento/respawn; depois do carregamento dos assets (~59 MB no Ricarten) ou de 7 s sem pacote, o cliente parava de desenhar NPCs e monstros.
  - **Correção:** `WorldHub.broadcast_auto_players` reenvia periodicamente todos os autoplayers visíveis a cada jogador (escopo global/área, alcance X/Z `0x200000` com shift 8 e limite `4096`, grupos de até 8 via `pack_play_data_entry_groups`); `PristonServer.tick_world` chama isso após `tick_monsters`/`respawn_due`. Testes: `test_broadcast_auto_players_filters_area_distance_and_keeps_global`, `test_broadcast_auto_players_chunks_groups_of_eight`, `test_tick_world_periodically_broadcasts_idle_npcs`.
- **Posições reais de monstros (`.spp` + `.smd`):**
  - `server/field_info.py::parse_start_points` aceita arquivos parciais como o C++ (`village-1.ase.spp`, 50 registros, 19 ativos); antes `village-1` era descartado.
  - Novo `server/stage_height.py`: lê `.smd` Stage 0.72/0.80 (materiais 320 B, vértices 28 B, faces 28/36 B), indexa triângulos em grade de 64 unidades e devolve a altura do chão por interpolação barycêntrica (fallback vértice mais próximo). Testes em `tests/python/test_stage_height.py` incluem arquivo sintético v72/v80, erros de truncamento e `fore-1.smd` real (altura 78875 no primeiro ponto).
  - `server/field_monsters.py::spawn_definitions(positions=...)`: grava monstros em posições absolutas (`fixed_position=True`), `x=StartPoint.x*256`, `z=StartPoint.z*256`, `y=altura-2*fONE` (como `smCHAR::SetPosi`), até `OpenLimit` por ponto (`*출현수`, padrão 3) e extras com `ptItemSettingPosi * 4 * fONE` (`SetStartPosNearChar`). Mapas sem `.spp` ativo (ex.: `village-2`, `pilai`) ficam sem monstros de campo como o C++.
  - `generate_world_json.py` usa `.spp` + `.smd` e regenera o catálogo em 26 s: **8.158 entradas** (antes 10.114), `fore-1` com 76 (1 NPC + 75 monstros; 62 regulares nos 62 pontos + 13 líder/escoltas), `village-2` com 36 NPCs e 0 monstros; nenhuma entrada com modelo vazio.
  - Testes atualizados/novos em `test_field_info.py`, `test_field_monsters.py` e `test_generate_world_json.py`; suíte total **824 testes verdes** (2 skip), `compileall` e `git diff --check` OK.
- **Storage placeholder:** `list_characters` agora remove o registro vazio (`placeholder`) junto com o slot da conta, como o `WebCheckCharFile` legado, permitindo recriar o nome; `Bad` continua preservado. Teste em `test_server_storage.py`.
- **`server.ini`:** `server/config.py` passou a expor `server_mode` (`*MODE`) e `event_hardcore` (`*EVENT_HARDCORE`, inclusive `2`), fechando a lacuna conhecida; testes em `test_server_config.py`. As demais chaves do C++ sem equivalente comportamental continuam preservadas em `options`.
- **Comparação dos clientes (web/wasm x nativo C++ legado):** mesmo código C++ do cliente (`PristonTale.vcxproj`, 178 fontes); o web troca Win32 por `ptwin` (Emscripten/emflags `-DPT_WEB -DPT_GFX_GL -DPT_USE_SDL`, `ptwin_net.cpp`, `ptwin_fs.cpp`, `ptwin_kernel.cpp`), usa WebGL/SDL2, streaming de assets via `data_startup.pack` + `data_manifest.txt` + IndexedDB e WebSocket `/ws.ashx`; o nativo usa Win32/Direct3D, Winsock TCP direto e arquivos locais. Ambos compartilham os layouts binários de pacote (`smCHAR_INFO` 464 B, `smTRNAS_PLAYERINFO` 504 B, etc.) e o mesmo servidor.
- **Comparação Python x C++ (configuração e carga):**
  - `server.ini`: o Python já lê todas as chaves usadas pelo `server.ini` atual (incluindo `*MODE`/`*EVENT_HARDCORE` agora); chaves C++ de segurança/MySQL/PK/eventos sem efeito no offline continuam só em `options`.
  - `.spc`: Python resolve os 36 NPCs fixos de `village-2` + `.npc` (nome, modelo, loja, armazém, posição/ângulo exatos); o C++ também copia o `smCHAR_INFO` binário completo do `.spc` (atributos/model2/ModelNameCode2) — o Python sintetiza um charinfo mínimo a partir do script, diferença a fechar se algum NPC precisar de stats binários.
  - `.spm`/`.spp`: limites, intervalo, `*출현수` (OpenLimit), frequências e líderes/escoltas são lidos; o catálogo estático agora usa os pontos `.spp` ativos reais e altura `.smd`. O C++ ainda tem spawner dinâmico por proximidade (`StartPointNearPlay`, `OpenInterval` em máscara de ticks, respawn/sleep e chefes por horário) que o Python aproxima com `WorldState.tick_spawner`/catálogo estático; eventos sazonais e scripts de chefe do C++ não estão todos portados.
  - Altura `.smd`: Python escolhe o triângulo mais alto que contém o ponto (barycêntrico), sem filtrar `MeshState`/tetos como `GetFloorHeight`; em pontes/telhados pode divergir do C++ (os pontos `.spp` atuais ficaram corretos no `fore-1`).
  - Rede: ambos usam os mesmos binários (`smCHAR_INFO` 464 B, `smTRNAS_PLAYERINFO` 504 B, `PLAYDATAGROUP` ≤8); o Python envia todo o catálogo da área na troca e depois só autoplayers visíveis no tick (1 s), enquanto o C++ filtra proximidade já na origem.
- **Comandos GM C++ ainda ausentes no Python (ativos no `OnSever.cpp`, fora trechos comentados):**
  - `/BeginnerBuff [days|off]`, `/XmasHat` (test-server, `AdminMode`/`*GM_CHEATS`);
  - `/접속제한인원` (limite de conexões em runtime, nível 2), `/접속가능코드` (código de checksum de cliente, nível 2), `/권한부여 <nome>` (copia nível admin);
  - `/성능설정 <código>` (cheat de item normal por 1 min, nível 1);
  - aliases coreanos: `/빌링아이템초기화` (`/init_premiumitem`), `/특화설정` (`/specific`), `/에이징내맘대로` (`/AgingSetting`), `/내경험치내놔!` (`/GiveMeExp!`), `/코드정보` (`/usercode`), `/계정정보` (`/userid`), `/이름정보` (`/username`), `/접근` (`/near`), `/호출` (`/call`), `/위치` (`/where`), `/소켓` (`/user`).
  - Comandos de party por chat `//동료정보|탈퇴|추방|해산|이임` existem no C++; o Python cobre convite/`/party` + pacotes de party, mas não esses atalhos de chat. `/reset_currency` está comentado no C++ e `/내돈다내놔!` também comentado (o ativo é `/GiveMeMoney!`, já presente).
- **Roadmap explícito de separação:** Python segue como implementação de referência e paridade com C++; Rust fica reservado para um núcleo isolado de concorrência/threads/network (mesmo protocolo binário, contrato por bytes→bytes), e Erlang/BEAM para supervisão/balanceamento entre servidores no futuro, ambos como serviços independentes — sem mover regras de jogo antes da paridade.
- **E2E visual (2026-12-26):** Playwright/Chrome headless no cliente web (`serve.py` em 8080) com a conta `pyvis2`/`PyTester`: `TRANS_PLAYDATA` atualizou a área 3 e o servidor fez `spawn npc area=3 count=36`; o cliente recebeu 18 `PLAYDATAGROUP` periódicos na janela do teste e passou a desenhar os NPCs em Ricarten (um deles visível já em `/tmp/opencode/py-vis8/03-world-loaded.png` e os mesmos ainda visíveis após 12 s em `/tmp/opencode/py-vis8/04-world-keepalive.png`, sob a neve). O cliente também confirmou os 36 autoplayers via `GETPLAYERINFO` antes disso. Mapas de campo usam os pontos `.spp` reais no catálogo; `village-2` fica sem monstros de campo como no C++. Processos de teste (servidor/site/browser) encerrados ao final.


## Progresso — geração real de itens dos cheats GM e entrega via PUTITEM/GETITEM (2026-12-26)

- **Catálogo (`server/item_requirements.py`):** `ItemRequirement` agora carrega os atributos completos do OpenItem (`unique`, `durability`, 8 `resistances`, 4 `damage`, `shooting_range`, `attack_speed`, `attack_rating`, `critical_hit`, `absorb`, `defence`, `block_rating`, `speed`, `potion_space`, `magic_mastery`, regenerações e `increase_*`, além de `local_name`); o parser cobre os marcadores legados e os aliases (`*라이프*`/`*생명력*`, etc.). Resolução de códigos ganhou os 20 aliases de gear nova `DA3xx`/`DA4xx` (`sinItem_NewGear.h`, ex.: `DA302 = 0x02017500`), busca em arquivos com nome em minúsculas/duplicados e índices lazy: `find(query)` aceita número/hex, chave de código, nome inglês ou coreano; `all_requirements()` devolve o catálogo resolvido (1.451 itens) e `get(code)` acha também arquivos únicos com nome fora do padrão.
- **Info e aging (`server/item_info.py`):** `item_info_from_requirement` preenche todos os offsets do `sITEMINFO` (durabilidade, resistências, dano, defesa, absorção, crítico, velocidade, regenerações, requisitos, restaurações, `UniqueItem`, etc.) com rolagem opcional (`rng`) ou determinística (`max_mode` ou ponto médio) e `seal`; `age_item_info`/`apply_item_aging` portam `SetAgingItem`/`sinSetAgingItemIncreState` por família (dano/ataque/durabilidade/crítico/bloqueio/defesa/absorção/mana, `ItemKindCode=2`, nível a cada 2 níveis de aging, re-selo do checksum com o mesmo head). Offsets exportados como constantes (`ITEM_*_OFFSET`).
- **Comandos (`server/gm_items.py`, `server/session.py`):**
  - `/@get <item>` (nível 3+; `*GM_CHEATS` libera nível 1+): resolve item/key/nome, recusa únicos e desconhecidos, gera `sITEMINFO` real e coloca no chão na posição do jogador (pacote `PLAYITEM`), com cabeçalho e checksum válidos.
  - `/AgingSetting <item> <grade> <class>` (nível 3+): gera o item com aging real (`SetAgingItem`), aplica o nível acrescido e coloca no chão; mantém mensagem de confirmação.
  - `/@put <nome> <item>` (nível 3+; `*GM_CHEATS` libera 1+): entrega a jogador online (ou a si mesmo) via `TRANS_ITEMINFO PUTITEM`; registra a oferta pendente no protocolo de destino e valida `GETITEM`.
  - `/DeckMeOut! [aging]` (nível 4+; `*GM_CHEATS` libera 1+): seleciona o melhor item por slot/classe/nível (famílias de arma por classe, armadura/robe por caster, botas, luvas, bracelete, amuleto, sheltom, 2 anéis, off-hand escudo/orbe quando aplicável, regra `+30`/nova gear, itens two-hand do C++), gera com `max_mode=True`, aplica aging preservando o nível original, envia `SM_TRANSCODE_GM_DECKOUT` (máscara de slots + contagem) e `PUTITEM` para cada item; mensagem com contagem/nível/aging.
  - `/set_effect <1-14>` (nível 4+; `*GM_CHEATS` libera 1+): porta a tabela `GmSetEffects` do C++, escolhe a arma da família da classe (ou qualquer arma), filtra armadura/robe por caster e entrega os itens via `PUTITEM`; mostra lista de efeitos no uso inválido.
  - `/init_premiumitem <1-13>` (nível 4+): exige timer ativo em `SessionState.premium_items` (`n -> expiração`), limpa o timer e envia `SM_TRANSCODE_PREMIUMITEM_INIT` + mensagem `(<nome>)Item Init Success`; `/get_primitem` lista os timers ativos em minutos.
- **Entrega de itens/ouro (`server/protocol.py`, `server/session.py`):** constantes `SM_TRANSCODE_PREMIUMITEM_INIT = 0x50326004` e `SM_TRANSCODE_GM_DECKOUT = 0x50326012`; `_pending_items` valida ofertas de `PUTITEM` e `_handle_get_item` agora devolve o eco `GETITEM` (40 B) ao cliente para aceitar itens entregues e moedas (`_pending_coins`), mantendo a validação de valor/anti-replay; `_handle_pickup_item` registra a oferta de itens não-moeda. O eco de moeda também corrige a confirmação local do cliente.
- **Testes:** novo `tests/python/test_gm_commands.py` (8 testes: get com item real/hex/nome/único/desconhecido, pickup+ack, AgingSetting, @put para outro/self/ack/erros, DeckMeOut máscara/itens/aging/caster, set_effect por classe/uso inválido, init_premiumitem ativo/inativo/get_primitem, níveis de acesso e `*GM_CHEATS`); novo `tests/python/test_gm_items.py` (5 testes de ordinal/regra de gear nova/arma 2 mãos, deck fighter/caster/shield e aging, set effects 1/2/13/erros, tabelas); `test_server_item_info.py` ganhou `ItemGenerationTests` (3 testes: catálogo/estatísticas/aliases, info+rolagem, aging arma/armadura/chapéu/erros); `test_chat_commands_extra.py`, `test_server_dialogue.py` e `test_server_session.py` ajustados para mensagens reais/novo eco GETITEM/preço de venda com durabilidade. Suíte completa **900 testes verdes** (2 skip), `compileall`, `node --check api-client/app.js` e `git diff --check` OK; nenhum processo de teste restante.
- **Lacunas remanescentes nesta fatia:** especialização de item por classe (`JobCodeMask`/`JobItem` e revisão de requisitos), `/specific` e `/itemdaysrevision` foram fechadas na seção seguinte; seguem o spawner dinâmico/chefes por horário e os scripts completos de mapa/evento do C++.

## Progresso — especialização de item (`JobCodeMask`/`JobItem`), `/specific`, `/itemdaysrevision` e filtro `MeshState` do `.smd` (2026-12-26)

- **Especialização OpenItem (`server/item_requirements.py`):** `ItemRequirement` ganhou `job_mask` (`**특화`), `random_job_masks` (`**특화랜덤`; inclui bits compartilhados de Assassin/Shaman/MartialArtist conforme `English/e_JobCode.h`), bônus `**` (`special_absorb`, `special_defence`, `special_speed`, `special_block_rating`, `special_attack_speed`, `special_critical_hit`, `special_shooting_range`, `special_magic_mastery`, `special_mana_regen`, `special_life_regen`, `special_stamina_regen`, `special_level_mana`, `special_level_life`, `special_attack_rating`, `special_damage`). Exporta `JOB_BIT_CODES`/`JOB_BITS_BY_CODE`.
- **Geração aplicada (`server/item_info.py`):** `item_info_from_requirement(..., job_code=, created_at=)` replica `CreateDefItem`: aceita só classes permitidas (bit aleatório ou `**특화`), rola especialização (20% geral / 30% no-special / forçada por `job_code`), grava `JobCodeMask` em 244 e `JobItem` (offsets 248..467: absorção/defesa/velocidade/bloqueio/ataque/crítico/saída/maestria/níveis/mana/life/regen), aplica `sSpecialRevision` (níveis/força/espírito/talento/destreza/health por bit, em `max_mode=True` usa o menor requisito como o `/DeckMeOut!`), soma +20% no preço e grava `dwCreateTime` (offset 492) opcional. `SPECIAL_JOB_REVISIONS` e constantes `ITEM_JOB_*` exportadas.
- **GM items (`server/gm_items.py`, `server/session.py`):** `select_deck`/`select_set_effect`/`pick_deck_item` propagam `job_code` e `created_at`; `/DeckMeOut!` (job do personagem), `/set_effect` e `/AgingSetting` (código de classe do argumento) geram com especialização; `/@get`/`/@put` usam a especialização ativa de `/specific`.
- **`/specific <class code>`:** nível 1+, guarda `SessionState.specific_job_code`/`specific_job_expires` (60 s; expira por `clock`), aplicado aos próximos itens de `/@get`, `/@put` e `/AgingSetting`.
- **`/itemdaysrevision <days>`:** nível 1+, aceita `-30..30`, guarda `item_time_adjust = dias*86400`/`expires` (60 s) e soma no `dwCreateTime` dos itens que o C++ ajusta (`DA1/DA2` low16 >= `0x2F00`, `OA1` low16 `0x3000/0x3100`, `OR2` low16 `0x2B00/0x2C00`); armas e demais itens ficam só com o horário atual do item (`clock`).
- **Filtro `.smd` (`server/stage_height.py`):** parser lê `MeshState` do material no offset 168 de cada registro de 320 B e normais das faces (`VectNormal` v72/v80); `StageHeightMap.height_at` considera só faces com `SMMAT_STAT_CHECK_FACE` (bit 0) e, em mapas `Field/LL/...` (`load_stage_smd` detecta segmento `LL`), ignora tetos `VectNormal.y > 4096` (`IS_CEILING`/`noCeil`), como `GetFloorHeight`. `parse_stage_smd(data, no_ceilings=)` também expõe `material_states`, `face_materials` e `face_normals`. Todos os `.smd` do catálogo foram relidos e `world.json` foi regenerado (8.158 entradas).
- **Testes:** `test_server_item_info.py` ganhou `test_item_specialisation_job_mask_stats_and_revisions` (13 testes no arquivo); `test_gm_items.py` ganhou `test_select_deck_applies_class_specialisation` (6); `test_gm_commands.py` ganhou `test_specific_and_itemdaysrevision_affect_gm_item_creation` (9); `test_stage_height.py` atualizado (`build_stage` com `MeshState=1` por padrão) e novos `test_mesh_state_filters_non_floor_faces`/`test_ll_ceilings_are_skipped_only_for_ll_maps` (7). Suíte completa **905 testes verdes** (2 skip), `compileall`, `node --check api-client/app.js` e `git diff --check` OK; `fore-1` real manteve altura 78875; nenhum processo de teste restante.

## Progresso — respawn natural ao amanhecer e respawn por tempo opcional (2026-12-26)

- **Regra padrão (`server/world.py`):** `DAWN_RESPAWN_HOUR = 6` e `next_dawn(now, dawn_hour=6)` calculam o próximo amanhecer local via `time.mktime` (respeitando o fuso/DST; se já passou das 06:00, vai para o dia seguinte). `WorldState(dawn_hour=...)` valida `0..23`. `damage_monster` agora agenda `PendingRespawn` para todo monstro morto: com `respawn_seconds > 0` usa `now + respawn_seconds` (respawn por tempo, comportamento anterior preservado); com `respawn_seconds <= 0` usa o próximo amanhecer local. `respawn_due(now)` (chamado por `PristonServer.tick_world` a cada tick, inclusive sem jogadores, e pela sessão) recria o mob no mesmo serial/posição/ângulo/vida cheia; o catálogo estático e o recarregamento por área continuam iguais.
- **Configuração opcional:** `parse_monster_inf` (`server/npc_info.py`) lê `*리스폰시간`, `*리젠시간`, `*재생시간`, `*부활시간`, `*RespawnTime` ou `*RespawnSeconds` (segundos, `max(0, valor)`) para `NpcDefinition.respawn_seconds`; `parse_monster_spawn_text` (`server/field_info.py`) aceita `*리스폰시간`/`*리젠시간`/`*RespawnTime`/`*RespawnSeconds` no `.spm` para `MonsterSpawnConfig.respawn_seconds`. `FieldMonsters._respawn_for` aplica o valor do mapa (se > 0) a todas as definições geradas (regulares, líderes e escoltas, tanto por `.spp` quanto no anel legado), senão preserva o valor de cada `.inf`. Nenhum arquivo de dados precisou mudar: todos os monstros atuais têm `respawn_seconds = 0` e passam a usar o amanhecer automaticamente.
- **Testes:** `test_npc_info.py::test_optional_respawn_time_key`; `test_field_info.py` cobre default 0, chaves opcionais e valor negativo; `test_field_monsters.py::test_map_respawn_time_overrides_spawn_definitions` (e default 0 em `test_spawn_definitions`); `test_server_world_inventory.py::test_map_monster_respawns_at_next_dawn_by_default` (próximo amanhecer antes/depois das 06:00, `dawn_hour` custom, validação, respawn no mesmo serial/posição/vida e `respawn_due(dawn-1)` vazio) e `test_monster_respawns_after_delay` reforçado com `respawn_at == now+5`; `test_server_app.py::test_tick_world_respawns_default_monsters_at_next_dawn` valida o tick periódico sem jogador. Suíte completa **909 testes verdes** (2 skip), `compileall`, `node --check api-client/app.js` e `git diff --check` OK; nenhum processo de teste restante.
- **Observação:** o spawner dinâmico por `.spp`/`*출현간격`/limite por ponto e o agendamento de chefes por horário continuam como lacuna separada; agora o respawn dos mobs já carregados nos mapas funciona automaticamente ao amanhecer ou por tempo quando configurado.

## Decisão de arquitetura alvo — núcleo autoritativo Rust + controle/supervisão Erlang/BEAM (2026-12-26)

- **Decisão (substitui a nota anterior de “Rust apenas rede/concorrência”):** o alvo de produção é **um único cluster distribuído**, não dois servidores independentes disputando o mesmo estado. **Rust** será o núcleo autoritativo do jogo e da carga (data plane); **Erlang/BEAM** será o plano de controle/supervisão (control plane); **WASM** será cliente fino consumindo API/WebSocket; **Python permanece como referência e núcleo de produção atual** até a funcionalidade e a paridade com o C++ estarem fechadas. Durante esta fase continuamos implementando e testando em Python; Rust/BEAM ainda não entram em produção nem como segundo dono de saves.
- **Rust (core/data plane):** shards autoritativos por área/região/personagem; tick, combate, movimento, inventário, dinheiro, lojas, quests, catálogo, transações e snapshots; edge HTTP/WebSocket (TLS/auth/rate limit/roteamento) ou gateway dedicado; backpressure, isolamento de tarefas, codecs binários compatíveis com o protocolo legado e métricas/tracing.
- **Erlang/BEAM (control plane/supervisão):** diretório de sessões/presença, roteamento entre shards, party/chat/trade/matchmaking, pub/sub e barramento de eventos; supervisão OTP dos coordenadores e dos workers Rust (processos externos monitorados com heartbeats, estratégias `one_for_one`/`rest_for_one`/`one_for_all`, backoff e limites de restart). *Let it crash*: processos leves isolados caem e reiniciam sem derrubar o shard; lógica pesada de combate/regra não roda como NIF dentro da VM. Comunicação Rust↔BEAM por contrato versionado (gRPC/protobuf/binário/Unix socket; NATS/Redis Streams entre VPS; TLS/mTLS/VPN), sem Distributed Erlang exposto na internet.
- **WASM (cliente fino):** renderização + input + cliente HTTP/WS same-origin; lojas/quests/catálogo/estado via API/eventos; assets por HTTP/CDN; o cliente nunca calcula recompensa, drop, compra, XP ou posição final. O servidor continua validando e aplicando tudo.
- **Consistência e falhas:** um único dono por personagem/shard; persistência transacional (Postgres/Redis) + outbox/event log; comandos idempotentes (chave de idempotência/sequência do cliente) e eventos de domínio para loja/quest; reconexão com token de sessão e retomada; replicação/consistência forte por personagem (dinheiro/inventário/quest) e eventual para presença/chat/ranking. Não existe garantia de “nunca falhar” em sistema distribuído; o objetivo é blast radius pequeno, recuperação automática, sem duplicar/perder compras, itens, ouro ou quests e com degradação controlada durante o restart.
- **Migração faseada:** (1) congelar contratos e golden tests usando o Python como oráculo; (2) Rust core em shard único compatível com o protocolo; (3) BEAM para sessão/presença/party/chat/trade e supervisão dos shards Rust; (4) migrar bounded contexts em ordem de risco (catálogo → loja/quests → chat/party/trade → mundo/combate); (5) trocar o cliente WASM para o edge `/api` + `/ws`; (6) aposentar o Python de produção mantendo-o como referência/offline. Até lá, o fluxo de trabalho continua 100% em Python com testes e E2E.

## Auditoria de segurança e higiene antes do commit (2026-12-26)

- **Revisão estática/SAST:** Bandit executado sobre `server/`, `tools/` e scripts da raiz; revisão manual de autenticação, superfície HTTP/WebSocket, parsing de caminhos/JSON, CSRF/Origin, headers CSP, segredos e arquivos ignorados. Nenhum achado crítico real; achados esperados/aceitos documentados: bind legado `0.0.0.0` do `python -m server` (o `start.py` força `127.0.0.1`), painel/API locais sem autenticação própria (por design, loopback), `/password 123` do admin como frase fixa de desbloqueio (exige conta+personagem listados em `admins.json`; não é segredo) e `urlopen` apenas para `127.0.0.1` no proxy.
- **XSS corrigido no painel admin (`[project]/src/web/admin.js` + cópia `admin.js`):** as tabelas de spawn de monstros/NPCs montavam `<td>` via `innerHTML` com o nome digitado; agora usam `document.createElement` + `textContent` (sem HTML interpretado) e listeners diretos no botão Remove. Teste E2E `tests/e2e/admin.test.js` injeta `<img onerror>` / `<svg onload>` e valida que não cria elementos/executa script e que o texto aparece literal.
- **XSS corrigido no cliente HTML (`api-client/app.js`):** `escapeText` era identidade (`String(value)`), então `targetInfo.innerHTML` interpretava nomes vindos da API; agora escapa `& < > " '`. Novo E2E `tests/e2e/api-client.test.js` serve o cliente com API stub contendo nome malicioso e valida que `#targetInfo` não cria `<img>`, não executa `onerror` e mostra `&lt;img`.
- **Hardening/limpeza:** `websocket_accept` usa `hashlib.sha1(..., usedforsecurity=False)` (SHA-1 é exigido pelo handshake RFC 6455, não é decisão de segurança; remove o único alerta HIGH do Bandit). `.gitignore` passou a ignorar `/conversations/` e `/temp_screenshot/` (transcrições/screenshots locais volumosos e privados; `APIKEY`, `admin_client.json`, `DataServer/`, `__pycache__/` e exports já eram ignorados). Nenhum segredo encontrado fora dos caminhos ignorados.
- **Limites operacionais:** painel/monitor e `GameApi` continuam sem TLS e são para loopback; para VPS usar proxy reverso TLS/autenticação (ver arquitetura alvo). Não há CORS liberado; escritas do monitor exigem `Content-Type: application/json` e `Origin` compatível com `Host`.
- **Helper e teste estáveis:** `tools/nvidia_api.py` restaurado (somente stdlib, chave via `NVIDIA_API_KEY`/`apikey`, testes `test_nvidia_api.py` verdes); `test_server_monitor.py` aguarda o log de saída junto com o status `crashed`, eliminando corrida do leitor de stdout; E2E do monitor usa `--api-port` livre e valida o proxy `/api/game/health` mesmo com outra instância `start.py` nas portas padrão.
- **Validação:** suíte Python completa **909 testes verdes** (2 skip), `compileall`, `node --check` dos JS alterados, E2E Node **8 testes verdes** (admin, api-client, lib, monitor) e `git diff --check` limpo; nenhum processo de teste restante. Bandit: 0 HIGH, 3 MEDIUM esperados/aceitos (bind legado `0.0.0.0`, `urlopen` loopback), 52 LOW informativos.
