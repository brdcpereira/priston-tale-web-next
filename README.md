# Priston Tale in the Browser

Host your own Priston Tale world and play it straight from a web page.
The whole game client runs in the browser (WebAssembly); the world runs in `server.exe` on your Windows PC.

**You only need Windows and its built-in web server (IIS).** No SQL, no database, nothing for players to install.

```
Player's browser  <== https / wss ==>  IIS website (ws.ashx bridge)  <== 127.0.0.1:10007 ==>  server.exe
```

- Everyone on one shared world, from any modern browser (Chrome, Edge, Firefox)
- The first login to an ID creates the account, so there's no registration page to set up
- Players' browsers keep the game files: after the first visit (~90 MB) they only download files that changed
- The 3.7 GB of game data loads on demand while playing, never all at once

---

## What's in this repo

This repo **is** the website folder, with the game server and source kept inside it.

```
priston-tale-web\
├─ index.html, game.js, game.wasm, sw.js, progress.js, config.js   the web page and game
├─ ws.ashx, web.config                                              bridge to server.exe, IIS settings
├─ data_startup.pack, data_manifest.txt                             start-up files, list of game files
├─ data\                                                            game data (3.7 GB)
└─ [project]\
   ├─ dist\server\    the game server: server.exe, server.ini, world data
   └─ src\            client and server source, browser port (src\web), build scripts
```

`web.config` stops IIS from serving `[project]` and `.git`, so the server files and source stay private even though they sit in the website folder.

Not included: player accounts (server.exe creates `DataServer\` on first login), logs, and build output.

## What you need

- **Windows 10, 11 or Server**: the PC that stays on while people play
- **About 9 GB of disk** for the download
- **A domain name**, only if friends will play from other places (a free dynamic-DNS name works)

---

## Setup

### 1. Download

Click **Code → Download ZIP** on GitHub and unzip it, or clone it:

```
git clone https://github.com/sungam3d/priston-tale-web.git C:\inetpub\priston
```

It's about 2.2 GB. The examples below use `C:\inetpub\priston`.

### 2. Turn on IIS

Right-click Start, open **Windows PowerShell (Admin)** or **Terminal (Admin)**, and run:

```
Enable-WindowsOptionalFeature -Online -All -FeatureName IIS-WebServerRole,IIS-WebServer,IIS-StaticContent,IIS-DefaultDocument,IIS-WebSockets,IIS-ManagementConsole
```

Prefer clicking? *Turn Windows features on or off* → *Internet Information Services* → *World Wide Web Services* → *Application Development Features*: tick **WebSocket Protocol**. Also tick *Web Management Tools* → **IIS Management Console**.

Then install Microsoft's free **URL Rewrite 2.1** and **Application Request Routing 3.0** for IIS (from iis.net), and turn on ARR's proxy in the same admin window:

```
& "$env:windir\system32\inetsrv\appcmd.exe" set config -section:system.webServer/proxy /enabled:true /commit:apphost
```

ASP.NET is not needed. The game's connection (`/ws.ashx`) is forwarded by IIS to server.exe itself, which
listens for it on `127.0.0.1` at its game port + 10 (10017). The rule is in the site's `web.config`.

> **Don't skip WebSocket Protocol, URL Rewrite or ARR.** Without them the game loads, but every login says it can't reach the server.

### 3. Point IIS at the folder

Open **IIS Manager** (search the Start menu for "IIS") → *Sites* → *Default Web Site* → *Basic Settings…*, and set **Physical path** to `C:\inetpub\priston`.

The application pool's defaults are fine.
If you put the folder outside `C:\inetpub`, give **IIS_IUSRS** Read access to it (right-click → Properties → Security).

### 4. Start the game server

Double-click `C:\inetpub\priston\[project]\dist\server\server.exe` and leave its window open.
Give it **1–2 minutes** to load the world. To shut the world down, use the window's menu **Quit**, or run
`server_stop.bat` in the same folder: both save everyone first. Closing the window (the X) does *not* stop
the server: it only hides it to its tray icon (double-click the icon to show it again).

Port 10007 is only used inside your PC. **Don't** open it in your firewall or router.

### 5. Play

On the same PC, open **http://localhost/**. The intro plays, then the login screen appears.
Type any ID and password: the first login creates the account, and later logins need the same password.

### 6. Let friends play (HTTPS)

Browsers only run the game on secure pages, so other PCs need an `https://` address:

1. Point a domain name (or a free dynamic-DNS name) at your internet connection.
2. Forward ports **80** and **443** on your router to this PC.
3. IIS Manager → *Default Web Site* → *Bindings…* → edit the **http** binding and set **Host name**, for example `play.example.com`.
4. Download [win-acme](https://www.win-acme.com), run `wacs.exe` as Administrator, choose **N: Create certificate (default settings)** and pick your site. It adds HTTPS and renews the certificate by itself.

Friends can now play at `https://play.example.com/`.

### Optional: keep the server running

To start server.exe when you sign in and restart it within 10 seconds if it ever stops, run this once in an admin PowerShell in the server folder:

```
powershell -ExecutionPolicy Bypass -File .\install_autostart.ps1
```

A watchdog (`server_watchdog.ps1`) then keeps exactly one server running, and a second copy started by hand is closed. To restart the world (after changing `server.ini`, say), run `server_restart.bat`. To stop it for good, run `server_stop.bat`, and `server_start.bat` to start it again. All of them quit the server with its menu's Quit, which saves everyone (`server_quit.ps1`).

---

## Running your world

- **Back up** `[project]\dist\server\DataServer`. It holds every account and character.
- **Forgotten password:** delete `DataServer\password\<ID>.pw`. The next login sets a new one.
- **Rates and settings:** edit `[project]\dist\server\server.ini`, then restart server.exe.
- **Clans** are made and run in game, with no clan website or database. Cost, level and how many owners,
  vice leaders and members a clan may have are the `*CLAN_...` lines in `server.ini`. Clans are saved in
  `DataServer\Clan\`. Details: [clan.md](clan.md).
- **Changed game files?** Players' browsers keep their copies until the file list changes, so rebuild it:
  `python [project]\src\web\make_manifest.py data data_manifest.txt`

## If something goes wrong

Add `?debugnet` to the address (`http://localhost/?debugnet`). The log under the game then shows every connection attempt.

| What you see | What to do |
|---|---|
| Login can't connect to the server | Is server.exe running, and has it had 2 minutes? Is **WebSocket Protocol** on (step 2)? Run `iisreset` after turning it on. |
| Black page or "SharedArrayBuffer" error | You're on `http://` from another PC. Use the `https://` address (step 6), or `http://localhost/` on the server PC. |
| `/ws.ashx` shows 404 or 502 instead of "Bad Request" | 404: URL Rewrite is missing (step 2). 502: server.exe isn't running yet, or ARR's proxy is off. "Bad Request" is the normal answer to a plain visit. |
| Game files fail to load (404s in F12 → Console) | The `data` folder or its `web.config` is missing. |
| "Please re-enter your password" | That ID already exists with another password. |

---

## Local web control panel

On Linux/macOS, start the Python game server, the local web client and a web monitoring dashboard with one command:

```
python3 start.py
```

It opens **http://127.0.0.1:8088/** in your browser. The dashboard shows each process (server and web client), PID, uptime, CPU/RAM, TCP ports open, host resource charts, and live logs with filter/search/pause. Buttons start, stop and restart each process or everything; **Abrir jogo** opens the web client, and **Abrir HTML** opens the simple API test client at `/app/`. Ctrl+C stops the server, the site and the dashboard cleanly.

Useful options: `--no-browser`, `--game-port`, `--bridge-port`, `--site-port`, `--monitor-port`, `--data-root`, `--config`, `--name-list`, `--log-level` and `--host`. The dashboard binds to `127.0.0.1` by default and has no authentication; do not expose it to untrusted networks. The game server keeps its data in `[project]/dist/server/DataServer` unless `--data-root` is passed.

The dashboard also has an **Administração do Servidor** panel that runs chat commands on the game server. It logs in with a dedicated admin character, so it needs credentials — either an `admin_client.json` next to the server's data root (`{"account": "...", "password": "...", "character": "..."}`) or the `PT_ADMIN_USER`, `PT_ADMIN_PASSWORD` and `PT_ADMIN_CHARACTER` environment variables (or `--admin-client /path/to/file.json`). The character must belong to the account, and the pair must be present in `admins.json` with the level you need. Commands typed without a leading slash are sent as commands (a bare `monster ...` would otherwise be world chat). Example: `/monster "Wild Buma" 3 100 200 300` spawns 3 at those coordinates; `/npc_spawn "Buma" 1 100 200 300` does the same for an NPC. Level 1-5 gates apply as in game.

The same spawn commands also work from the in-game **Commands** panel (bottom bar): the "Monster Spawn" and "NPC Spawn" sections build the command lines and send them through the game's chat (they are also copied to the clipboard, so Ctrl+V always works as a fallback).

In game, to unlock server commands, type `/login admin` and then `/password 123`. When the account and character match an entry in `admins.json`, this gives admin level 4 (or the entry's level, if higher), ignoring IP — so it also works through the browser bridge, which always arrives as `127.0.0.1`.

The server also answers the remaining chat commands documented in the in-game Commands panel: `/area_users`, `/userid`, `/username`, `/usercode`, `/localtime`, `/get_guid`, `/get_player_info` (alias `/get_info_player`), `/disable_whisper`, `/enable_whisper`, `/couple`, `/party`, `/TRADE>`, `/CLAN>`, `/GiveMeExp!` and `/ShowMeTheExp!`.

Korean legacy aliases are accepted too: `/귓말거부`, `/귓말허용`, `/빌링아이템초기화` (`/init_premiumitem`), `/성능설정` and `/특화설정` (`/specific`), `/에이징내맘대로` (`/AgingSetting`), `/내경험치내놔!` (`/GiveMeExp!`), `/코드정보` (`/usercode`), `/계정정보` (`/userid`), `/이름정보` (`/username`), `/접근` (`/near`), `/호출` (`/call`), `/위치` (`/where`) and `/소켓` (`/user`). The helper NPCs also answer the daily beginner blessing, testable with `/BeginnerBuff [days|off]`, and `/XmasHat` puts a Santa Hat in the record bag (use it from the bag to receive the 24 h blessing). Party chat shortcuts `//동료 <name>` (invite), `//동료정보`, `//동료탈퇴`, `//동료추방 <name>`, `//동료해산` and `//동료이임 <name>` operate on the same party registry; `/접속제한인원 [n]` updates the live connection limit, `/접속가능코드 [code]` manages up to 32 allowed client checksum codes (warn-only logging for now) and `/권한부여 <name>` copies the caller's admin level to an online player.

The GM item cheats now generate real items from the OpenItem catalog (`server/item_requirements.py`, `server/item_info.py`, `server/gm_items.py`): `/@get <item>` drops a rolled item on the ground (code, key, quoted name, numeric code; unique items refused), `/@put <name> <item>` delivers it to an online player's bag via `PUTITEM`/`GETITEM` (self or another player, including the ack echo), `/AgingSetting <item> <grade> <class>` drops an aged item using the legacy `SetAgingItem` rules, `/DeckMeOut! [aging]` sends `GM_DECKOUT` plus the best wearable weapon/armor/accessories for the class and level at max stats, `/set_effect <1-14>` gives the class weapon/robe/armor/jewels for the selected legacy set, and `/init_premiumitem <1-13>` resets an active premium-item timer (`SM_TRANSCODE_PREMIUMITEM_INIT`). The catalog reads full `sITEMINFO` stats from OpenItem, resolves the legacy 3-digit new-gear keys (`DA3xx`/`DA4xx`) and case-insensitive/duplicate filenames, rolls class specialisation (`JobCodeMask`, `JobItem` bonuses, requirement revision and +20% price like `CreateDefItem`), and `/get_primitem` reports active premium timers. `/specific <class code>` (1 minute) forces the specialisation of items created by `/@get`/`/@put`/`/AgingSetting`, and `/itemdaysrevision <days>` (`-30..30`, 1 minute) shifts `dwCreateTime` of time-limited armor/accessories created by those commands.

Tests: `python3 -m unittest discover -s tests/python -v` covers the process manager, ports, logs, HTTP API, the admin client and a full `start.py` integration run. The browser tests (dashboard + admin panel) run with `NODE_PATH=/home/sv/projetos/node_modules node --test tests/e2e/*.test.js` (Playwright + Chrome required).

## Legacy C++ server via Wine (separate from the Python server)

On Linux, the legacy C++ server (`[project]/dist/server/server.exe`, 64-bit) can run under Wine
in its own isolated runtime, with its own `DataServer`, without touching the Python server or its data:

```
tools/run_c_server_wine.sh
```

The first run copies the server files and assets (~3.8 GB) to `.c-server/` and creates a dedicated
Wine prefix there. It then starts `server.exe` (ports `10007` game and `10017` native WebSocket bridge)
and the local web client (`serve.py`) on `http://127.0.0.1:8080/` pointing at it. Ctrl+C stops both.
Because the C++ server uses fixed ports `10007`/`10017`, stop the Python server first or move the
Python side to other ports (`--game-port`, `--bridge-port`, `--site-port`) and its own `--data-root`.

Options: `--runtime-dir DIR`, `--wineprefix DIR`, `--site-port PORT`, `--no-web`, `--refresh-assets`,
`--prepare-only`, `--stop` and `--source DIR` (details in `--help`). The server opens an X window
("Hotuk GameServer"), so a desktop display (or `xvfb-run`) is required.

## Python server parity and split roadmap

The Python server is the reference modern implementation and tracks the legacy C++ server where the formats are known:

- `server.ini`: all keys used by the current sample are parsed (including `*MODE` and `*EVENT_HARDCORE 2`); unknown keys stay in `ServerConfig.options`.
- World load: `.spc` fixed NPCs + `.npc` scripts, `.spm` monster frequencies/limits/leaders, `.spp` active start points and `.smd` stage heights (0.72/0.80) are read into `world.json`. `.smd` faces are filtered by the material `MeshState` `SMMAT_STAT_CHECK_FACE` bit (and Laxe Lore `Field/LL/...` ceilings with `VectNormal.y > 4096`) like `smSTAGE3D::GetFloorHeight`. Fixed NPCs keep the full legacy 464-byte `smCHAR_INFO` template from `.spc` (serialized as `char_info_base64`), preserving model code 2, attributes and spare fields in `PLAYERINFO`/`GETPLAYERINFO` packets. Monsters stand on real start points (`x/z * fONE`, ground height minus `2*fONE`, `ptItemSettingPosi * 4 * fONE` for extra group members); maps with no active `.spp` points get no field monsters, as in the C++ server. Killed map monsters respawn automatically at the next local dawn (`06:00`, `DAWN_RESPAWN_HOUR`/`WorldState(dawn_hour=...)`) while `respawn_seconds` is `0`; when a positive `respawn_seconds` is configured (world.json, monster `.inf` `*리스폰시간`/`*리젠시간`/`*RespawnTime` or map `.spm` `*리스폰시간`/`*리젠시간`/`*RespawnTime`) the timed respawn is used instead. Area unload/re-enter behavior is unchanged.
- Network: the server periodically resends `PLAYDATAGROUP` for NPCs/monsters visible to each player (area/global scope, X/Z range, groups of up to 8), which the client requires to keep autoplayers drawn (its 7 s timeout).
- Saves: never-saved character placeholders are removed from the account together with their empty record file on character-list read, so names can be recreated.
- Beginner blessing and Santa Hat (`server/premium_buffs.py`): helper NPCs with `*이벤트코드 121` (`Teacher01-03`) grant the daily blessing (kind/grand/divine: 60/120/180 minutes, EXP +50/75/100%, drop +30%, HP/MP/absorption by level range), persisted in `sGAME_SAVE_INFO` (`save+392`); the Santa Hat (`SP170`) gives the 24 h kind blessing (`save+412`), stacks with it, and drops rarely while `*ENABLE_CHRISTMAS` is on. `/BeginnerBuff [days|off]` and `/XmasHat` expose the legacy GM test commands, and the record layout offsets now match `sGAME_SAVE_INFO` (`RECORD_SKILL5` at `save+376`).
- Buff time (`server/session.py`): the buff duration now counts **only active field combat**, not offline wall-clock time. It is paused in city maps (no field monsters), starts counting on the first monster hit, keeps counting while attacking and for 5 minutes after the last hit, then pauses until the next hit. `GET /api/characters/{name}/buffs` reports `remaining_seconds`, `running`, `paused_reason` (`city`/`no_combat`/`idle`/`manual`/`offline`/`expired`) and the two buffs; `POST /api/characters/{name}/buffs/{beginner|xmas}/{play|pause}` toggles manual pause/play for an online character.

Known gaps are tracked in `IMPLEMENT.md` (dynamic spawner/hourly boss scripts; full C++ map/event scripts).

Target architecture (decision of 2026-12-26): production will be one distributed cluster, not two independent servers writing the same saves. **Rust** is the authoritative game core/data plane (shards by area/character, tick/combat/inventory/money/shop/quests, protocol/WebSocket/API edge, backpressure and transactions). **Erlang/BEAM** is the control plane and supervision layer (session/presence directory, party/chat/trade/matchmaking, pub/sub and shard routing, OTP supervision trees with *let it crash*/restart strategies, lightweight isolated processes). **WASM** is a thin client: it renders and calls same-origin HTTP/WS API, never deciding rewards/drops/money/quest state. **Python remains the reference implementation and current production core** until functionality and C++ parity are complete; the Rust/BEAM split starts only after that, using Python tests as the oracle. Persistence must move to transactional storage with an outbox/event log (Postgres/Redis), one owner per character/shard, idempotent commands, reconnect/resume and small blast radius; no dual writes and no shared `DataServer` files across nodes. Rust shard workers are supervised as external processes (no game rules as BEAM NIFs); the realistic goal is fault containment, automatic restart/recovery and no duplicate/lost purchases, items or quests, not a promise that failures never happen. Migration order: freeze contracts/golden tests, Rust core single-shard, BEAM control/supervision, migrate bounded contexts, switch the WASM edge, then retire Python from production while keeping it as reference/offline tooling.

## Local HTTP JSON API

The Python server can expose a loopback HTTP JSON API with almost the whole live state and the
main administrative operations (the monitor starts it on `127.0.0.1:10018` by default):

```
python3 start.py                 # API at http://127.0.0.1:10018/api/
# or directly:
python3 -m server --api-port 10018   # token in DataServer/api_token or PT_API_TOKEN
```

Every route except `GET /api/health` needs `Authorization: Bearer <token>`. With `start.py` the
monitor generates a per-run token and proxies the API at `http://127.0.0.1:8088/api/game/...`
(same security model as the dashboard: local only, no dashboard authentication). When the server
is started directly, pass `--api-token`, set `PT_API_TOKEN`, or read the generated
`DataServer/api_token` (mode 0600). Use `--api-port 0` in `start.py` to disable the API.

Routes (all JSON; `POST/PUT/DELETE` bodies are JSON objects):

| Method + path | Purpose |
|---|---|
| `GET /api/health` | liveness (no token) |
| `GET /api/status` | ports, players, NPC/monster counts, catalog size, uptime |
| `GET /api/config` | parsed `ServerConfig` |
| `GET /api/world`, `/api/world/catalog`, `/api/world/npcs[/{serial}]` | live NPCs/monsters, pending respawns and catalog |
| `GET /api/world/maps` | areas with names, catalog/live counts and bounds/center |
| `POST /api/world/activate` | load the catalog for an `area` into the live world (mirrors entering a map) |
| `GET /api/skills` | skill definitions (damage multiplier, level, cost, cooldown) |
| `POST /api/world/spawn` | spawn by `name` (+ optional `monster`), `index` or `definition`; optional `position`, `angle`, `serial`, `area`, `state`, `global_scope` |
| `DELETE /api/world/npcs/{serial}` | despawn |
| `GET /api/world/npcs/{serial}/shop` | merchant items from `OpenItem` (name, price, weight, requirements) |
| `GET /api/world/npcs/{serial}/quests?character=` | quest offers and active quests for the NPC/character |
| `POST /api/world/damage`, `/respawn`, `/tick`, `/clear` | monster damage/kill, due respawns, tick now, clear world |
| `POST /api/characters/{name}/status/allocate` | spend free status points (`attribute`, `points` or direct stat keys) with legacy budget `99 + (level-1)*5 + quest bonus` |
| `POST /api/characters/{name}/items/use` | consume a potion from the record (`item_index` or `item_code`), restore life/mana/stamina (clamped to max), update weight, and mirror vitals online (`sync_character_vitals` + relog notice) |
| `GET /api/characters/{name}/buffs` | beginner/Santa Hat buff status: remaining combat seconds, running/paused reason, helper/tier/bonuses |
| `POST /api/characters/{name}/buffs/{beginner\|xmas}/play`, `/pause` | manual Play/Pause for one buff of an online character (automatic city/5-min-idle/offline pauses still apply) |
| `POST /api/characters/{name}/skills/learn`, `/skills/use` | learn/rank a skill using `SkillLedgerStore` with the legacy level/quest SP budget; use a learned skill with cooldown enforcement and optional `target_serial` + `base_damage` damage (`damage_multiplier`) with monster death broadcast |
| `POST /api/characters/{name}/shop/buy`, `/shop/sell`, `/quests/accept`, `/quests/abandon` | real shop buy/sell into the record (money/weight/requirements/potion space) and persistent quest state |
| `POST /api/parties/invite`, `/accept`, `/leave`, `/kick`, `/transfer`, `/chat` | live party actions on online players with the same `PARTY_REQUEST`/`PARTY_UPDATE`/`PARTY_PLAYUPDATE`/`PARTY_RELEASE`/whisper packets and observer events |
| `POST /api/trades/request`, `/accept`, `/confirm`, `/cancel` | live trade handshake between online players relayed through `SM_TRANSCODE_TRADE_REQUST` with observer events |
| `GET /api/world/npcs/{serial}/warehouse?character=` | warehouse NPC + stored items/money |
| `POST /api/characters/{name}/warehouse/deposit`, `/withdraw`, `/money` | move one inventory item / warehouse slot / gold between record and `DataServer/warehouse` (same 788-byte slot layout as the client) |
| `GET /api/players[/{serial}]` | online players (serial, account, position, angle, level, job, life) |
| `POST /api/players/{serial}/message`, `/kick`; `POST /api/broadcast` | chat message, disconnect, server broadcast |
| `GET /api/preview/players`, `/preview/players/{serial}` | admin observer: online players with account/IP/level/life/angle and selected-player trail |
| `GET /api/preview/events?after=&limit=&serial=&account=&type=` | incremental live events (enter/leave/move/area/life/chat/command) for character/account logs |
| `GET /api/preview/trail/{serial}?limit=` | movement trail points (area, position, angle, seq/time) |
| `GET /api/ground`; `DELETE /api/ground/{serial}` | ground items |
| `GET /api/parties`, `/trades`, `/clans` | registry snapshots |
| `GET/POST /api/accounts`, `GET /api/accounts/{id}`, `/characters`, `POST /api/accounts/{id}/characters` (`{"name": "...", "starter": true}` also writes a minimal record), `DELETE /api/accounts/{id}/characters/{name}` | account/character management |
| `GET/PUT /api/accounts/{id}/characters/{name}/record` | record as base64 |
| `GET /api/characters/{name}` and `/currency`, `/warehouse`, `/quests`, `/prestige`, `/force-orb`, `/skills`, `/sheet`, `/status` | character profile (sheet = record header, parsed inventory and record skills; status = attributes, free points and legacy budget) |
| `GET /api/audits`, `/api/audits/{drops\|recovery\|movement\|rates}?limit=` | JSONL audit tails |
| `GET /api/ledgers/{drops\|recovery\|force-orbs}` | in-memory ledger snapshots |
| `GET /api/admin/policy`, `POST /api/admin/command` | admin policy and GM chat command via loopback admin client |

`POST /api/admin/command` uses the same `admin_client.json`/`PT_ADMIN_*` credentials as the
dashboard admin panel. Keep the API on `127.0.0.1`; it can run game commands and edit characters.

Security note (audit 2026-12-26): both the monitor (including `/api/game/...` proxy and `/app/`)
and `GameApi` are loopback development surfaces. The game API requires the per-run bearer token
except `GET /api/health`; monitor writes require JSON and a matching `Origin` when one is sent,
and there are no CORS headers. `start.py` binds the game server to `127.0.0.1` (running
`python3 -m server` directly keeps the legacy `0.0.0.0` default, so pass `--host 127.0.0.1`).
Do not expose these ports to untrusted networks without a TLS/auth reverse proxy. Server-provided
names in the HTML clients are rendered as text; the in-game `/login admin` + `/password 123`
commands only unlock levels for an account/character pair already listed in `admins.json`.

### Simple HTML client (`/app/`)

A separate, dependency-free HTML/CSS/JS page consumes the same API and is served by the monitor
(same origin as the `/api/game/` proxy) at **http://127.0.0.1:8088/app/** after `python3 start.py`:

- account and character select/create/delete/login (profile, record, inventory, weight, money);
- **status do personagem** with the legacy budget (`99 + (level-1)*5 + quest bonus`), free
  status points and an **Adicionar status** button/select to spend points on Strength, Spirit,
  Talent, Dexterity or Health;
- map select + `/world/activate`, 2D canvas map, X/Y/Z readout, click-to-walk, WASD/arrows,
  destination select with distance, estimated time for the selected speed and route waypoints;
- **NPC modal on arrival** (also via **Interagir com NPC próximo**): shop section lists the
  merchant's real `OpenItem` items with price/weight/requirements, buys into the character
  record (money, weight, potion space and requirements enforced), and sells inventory items
  (potions/quests/money blocked like the legacy server); quest section shows available quests
  with **Aceitar quest** / **Recusar** buttons and active quest progress, persisted through the
  quest state API; warehouse NPCs show the **Baú / Armazém** section to deposit/withdraw items
  and gold;
- **Poções:** botão **Usar** na linha de cada poção do inventário e botão **Usar poção** no
  combate consomem o item do record via `items/use`, aplicam a restauração real (`PL101`/`PM101`/
  `PS101`...), atualizam vida/mana/stamina/peso na ficha e sincronizam o jogador online; a
  tabela de inventário mostra os valores de restauração e só habilita poções utilizáveis.
- **Buffs de combate:** card **Buffs de combate — play / pause** mostra bênção de iniciante e
  chapéu de natal com tempo restante, estado `▶ Ativo` / `⏸ Pausado` (cidade, sem ataque há 5 min,
  pausa manual ou offline) e botões **Play/Pause** por buff; o contador só corre em campo batendo
  em monstros e pausa na cidade/offline.
- **Skills:** select de skills do catálogo com nível/custo/cooldown + botão **Aprender skill**
  (persiste no ledger e mostra SP restantes); no combate, escolher uma skill aprendida chama
  `/skills/use` com o multiplicador real, registra cooldown e aplica dano no monstro (morte
  refletida na área), desligando o auto ataque se houver erro de cooldown/skill.
- **Party / troca ao vivo:** card com dois selects de jogadores online (A age, B é alvo/par) para
  enviar/aceitar convite de party, sair, expulsar, transferir liderança, chat de party e pedir/
  aceitar/confirmar/cancelar troca, exibindo os snapshots de `/parties` e `/trades` e registrando
  os eventos no log do preview.
- **Auto ataque:** checkbox na área de combate repete o ataque no alvo selecionado
  (intervalo de 800 ms), continua no próximo monstro após matar e desliga sozinho quando não há
  mais alvos; o dano/HP/eventos são os mesmos do ataque manual.
- **Status/compra ao vivo:** alterações de atributos e compras da loja feitas pelo HTML também
  atualizam na hora o `char_info`/sessão do jogador online (servidor/3D), avisam o cliente por
  chat para relogar se a tela ainda mostrar valores antigos, e a ficha HTML é recarregada
  periodicamente a partir do record; a morte de monstro causada pelo HTML é transmitida aos
  clientes da área (`PLAYDATAGROUP` de morte).
- combat: monster select, enemy HP/level/position and player HP bars, skill select, damage via
  `POST /api/world/damage`, respawn info and combat log;
- **Admin preview / observador:** select de jogadores online para acompanhar em tempo real
  (área, X/Y/Z, ângulo, nível, HP, conta/IP, trilha de movimento no canvas, log incremental de
  eventos por personagem/conta) sem alterar o jogo; campos opcionais para enviar mensagem ao
  jogador selecionado e comando GM (via `POST /admin/command`), além do filtro de log por jogador
  ou todos.
- chest/warehouse, currency, prestige, quests, skills/force-orb and world table with spawn,
  despawn, tick and due-respawn controls.

It lives in `api-client/` (`index.html`, `styles.css`, `app.js`) and needs no build step or
external assets. The 3D wasm client (`[project]/src/web/serve.py`) remains untouched.
The dashboard header has an **Abrir HTML** shortcut next to **Abrir jogo** pointing to `/app/`.
Both clients share the same game/API backend: a behavior or feature fixed in one client must be
checked/mirrored in the other when applicable.

## Building from source

See **[BUILDING.md](BUILDING.md)**: tools to install, where Emscripten must go, the `[project]` folder-name
workaround, and which files to copy into place. In short:

- **Server:** Visual Studio 2022 C++ with ATL/MFC, then `build.bat Release GL` in `[project]\src` → `bin\ReleaseGL\server.exe`.
- **Browser client:** Emscripten 6.0.12 in `[project]\emsdk`, then `python web\build_web.py --release` from a bracket-free link to `[project]\src` → `web\out\game.js` + `game.wasm`.
- **Test without IIS:** `python [project]\src\web\serve.py 8080 .` serves this folder on http://localhost:8080/ with the same WebSocket bridge.

Priston Tale and its game data belong to their original publishers. This project is a fan-made web port for hosting your own world.
