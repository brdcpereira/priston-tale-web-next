#!/usr/bin/env bash
# Sobe o servidor C++ legado (server.exe) via Wine num ambiente isolado,
# com DataServer próprio, separado da versão Python (start.py).
# Opcionalmente sobe também o cliente web local (serve.py) apontando para ele.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
DEFAULT_SOURCE="$REPO_ROOT/[project]/dist/server"
WEB_SERVE="$REPO_ROOT/[project]/src/web/serve.py"

GAME_PORT=10007
BRIDGE_PORT=10017
READY_TIMEOUT="${PT_C_SERVER_READY_TIMEOUT:-180}"
WINE_CMD="${PT_C_SERVER_WINE:-wine}"
PYTHON_CMD="${PT_C_SERVER_PYTHON:-python3}"

ASSET_ENTRIES=(server.exe SDL2.dll server.ini BlessCastle.dat Top10.ini
		char Field GameServer Bellatra PostBox FuncBox)
REQUIRED_ENTRIES=(server.exe server.ini)

SOURCE_DIR="$DEFAULT_SOURCE"
RUNTIME_DIR="$REPO_ROOT/.c-server"
WINE_PREFIX=""
SITE_PORT=8080
NO_WEB=0
REFRESH_ASSETS=0
PREPARE_ONLY=0
STOP_ONLY=0

usage() {
	cat <<'EOF'
Uso: tools/run_c_server_wine.sh [opções]

Sobe o servidor C++ legado ([project]/dist/server/server.exe) via Wine num
ambiente isolado (.c-server/ por padrão: cópia dos assets + DataServer próprio),
separado da versão Python. Também sobe o cliente web local (serve.py) apontando
para esse servidor, a menos que --no-web seja usado.

O servidor C++ usa portas fixas 127.0.0.1:10007 (jogo) e 127.0.0.1:10017
(bridge WebSocket nativo). Para rodar junto com a versão Python, mova a versão
Python para outras portas e outro --data-root.

Opções:
  --runtime-dir DIR   diretório isolado do C++ (padrão: .c-server na raiz)
  --wineprefix DIR    prefixo Wine (padrão: DIR/wineprefix dentro do runtime)
  --source DIR        origem dos assets (padrão: [project]/dist/server)
  --site-port PORT    porta do cliente web (padrão: 8080)
  --no-web            sobe só o servidor C++, sem serve.py
  --refresh-assets    recopia os assets da origem (mantém DataServer e Wine)
  --prepare-only      apenas prepara a cópia isolada e sai (não abre Wine)
  --stop              encerra a instância iniciada por este script e sai
  -h, --help          mostra esta ajuda

Ambiente:
  PT_C_SERVER_READY_TIMEOUT  segundos de espera pelo servidor (padrão: 180)
  PT_C_SERVER_WINE           comando do Wine (padrão: wine)
  PT_C_SERVER_PYTHON         comando do Python (padrão: python3)
EOF
}

die() {
	echo "erro: $*" >&2
	exit 1
}

max_int() {
	local value="$1" limit="$2"
	[[ "$value" =~ ^[0-9]+$ ]] || return 1
	(( 10#$value >= 1 && 10#$value <= limit ))
}

while (($#)); do
	case "$1" in
	--runtime-dir)
		(($# >= 2)) || die "--runtime-dir exige um diretório"
		RUNTIME_DIR="$2"
		shift 2
		;;
	--wineprefix)
		(($# >= 2)) || die "--wineprefix exige um diretório"
		WINE_PREFIX="$2"
		shift 2
		;;
	--source)
		(($# >= 2)) || die "--source exige um diretório"
		SOURCE_DIR="$2"
		shift 2
		;;
	--site-port)
		(($# >= 2)) || die "--site-port exige uma porta"
		SITE_PORT="$2"
		shift 2
		;;
	--no-web) NO_WEB=1; shift ;;
	--refresh-assets) REFRESH_ASSETS=1; shift ;;
	--prepare-only) PREPARE_ONLY=1; shift ;;
	--stop) STOP_ONLY=1; shift ;;
	-h | --help) usage; exit 0 ;;
	*) die "opção desconhecida: $1 (use --help)" ;;
	esac
done

max_int "$SITE_PORT" 65535 || die "porta inválida para --site-port: $SITE_PORT"

RUNTIME_DIR="$(realpath -m -- "$RUNTIME_DIR")"
SOURCE_DIR="$(realpath -m -- "$SOURCE_DIR")"
if [[ -z "$WINE_PREFIX" ]]; then
	WINE_PREFIX="$RUNTIME_DIR/wineprefix"
else
	WINE_PREFIX="$(realpath -m -- "$WINE_PREFIX")"
fi

port_open() {
	local port="$1"
	(exec 3<>"/dev/tcp/127.0.0.1/$port") >/dev/null 2>&1
}

stop_pid() {
	local pid="$1" i
	[[ -n "$pid" ]] || return 0
	if kill -0 "$pid" 2>/dev/null; then
		kill "$pid" 2>/dev/null || true
		for i in {1..20}; do
			kill -0 "$pid" 2>/dev/null || break
			sleep 0.1
		done
		if kill -0 "$pid" 2>/dev/null; then
			kill -9 "$pid" 2>/dev/null || true
		fi
	fi
	wait "$pid" 2>/dev/null || true
}

# server.exe saves everybody and leaves by itself when it finds stop.now (it looks every 1.6 s);
# killed only if it does not
stop_server() {
	local pid="$1" i
	[[ -n "$pid" ]] || return 0
	if kill -0 "$pid" 2>/dev/null; then
		: >"$RUNTIME_DIR/stop.now"
		for i in {1..80}; do
			kill -0 "$pid" 2>/dev/null || break
			sleep 0.1
		done
	fi
	stop_pid "$pid"
	rm -f -- "$RUNTIME_DIR/stop.now"
}

stop_saved() {
	local any=0 name pidfile pid
	for name in site server; do
		pidfile="$RUNTIME_DIR/$name.pid"
		[[ -f "$pidfile" ]] || continue
		pid="$(cat -- "$pidfile" 2>/dev/null || true)"
		if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; then
			if [[ "$name" == server ]]; then stop_server "$pid"; else stop_pid "$pid"; fi
			any=1
		fi
		rm -f -- "$pidfile"
	done
	if [[ -d "$RUNTIME_DIR" ]] && command -v wineserver >/dev/null 2>&1; then
		WINEPREFIX="$WINE_PREFIX" WINEDEBUG=-all wineserver -k >/dev/null 2>&1 || true
	fi
	if ((any)); then
		echo "Instância do servidor C++ parada ($RUNTIME_DIR)."
	else
		echo "Nada em execução neste runtime ($RUNTIME_DIR)."
	fi
}

prepare_assets() {
	local name copied=0
	[[ -d "$SOURCE_DIR" ]] || die "fonte não encontrada: $SOURCE_DIR"
	for name in "${REQUIRED_ENTRIES[@]}"; do
		[[ -e "$SOURCE_DIR/$name" ]] || die "arquivo obrigatório ausente na fonte: $SOURCE_DIR/$name"
	done
	mkdir -p -- "$RUNTIME_DIR" "$RUNTIME_DIR/DataServer"
	if ((REFRESH_ASSETS)); then
		for name in "${ASSET_ENTRIES[@]}"; do
			rm -rf -- "${RUNTIME_DIR:?}/$name"
		done
		rm -f -- "$RUNTIME_DIR/.assets-ready"
	fi
	for name in "${ASSET_ENTRIES[@]}"; do
		[[ -e "$SOURCE_DIR/$name" ]] || continue
		if [[ ! -e "$RUNTIME_DIR/$name" ]]; then
			if ((copied == 0)); then
				echo "Copiando arquivos do servidor C++ para $RUNTIME_DIR (primeira vez; ~3,8 GB)..."
			fi
			cp -a --reflink=auto -- "$SOURCE_DIR/$name" "$RUNTIME_DIR/$name" ||
				die "falha ao copiar $name para $RUNTIME_DIR"
			copied=$((copied + 1))
		fi
	done
	: >"$RUNTIME_DIR/.assets-ready"
}

if ((STOP_ONLY)); then
	stop_saved
	exit 0
fi

prepare_assets
if ((PREPARE_ONLY)); then
	echo "Ambiente preparado em $RUNTIME_DIR (DataServer isolado em $RUNTIME_DIR/DataServer)."
	exit 0
fi

command -v "$WINE_CMD" >/dev/null 2>&1 ||
	die "Wine não encontrado ($WINE_CMD). Instale o wine64 para subir o servidor C++."
if ((NO_WEB == 0)); then
	command -v "$PYTHON_CMD" >/dev/null 2>&1 || die "Python não encontrado ($PYTHON_CMD)."
	[[ -f "$WEB_SERVE" ]] || die "serve.py não encontrado: $WEB_SERVE"
fi

for port in "$GAME_PORT" "$BRIDGE_PORT"; do
	if port_open "$port"; then
		die "porta $port já está em uso (pare o servidor Python/start.py ou outro processo)"
	fi
done
if ((NO_WEB == 0)) && port_open "$SITE_PORT"; then
	die "porta $SITE_PORT já está em uso; use --site-port OUTRA ou --no-web"
fi

CLEANED=0
SERVER_PID=""
SITE_PID=""

cleanup() {
	((CLEANED)) && return 0
	CLEANED=1
	trap - EXIT INT TERM
	stop_server "$SERVER_PID"
	stop_pid "$SITE_PID"
	if command -v wineserver >/dev/null 2>&1; then
		WINEPREFIX="$WINE_PREFIX" WINEDEBUG=-all wineserver -k >/dev/null 2>&1 || true
	fi
	rm -f -- "$RUNTIME_DIR/server.pid" "$RUNTIME_DIR/site.pid"
}

on_signal() {
	cleanup
	exit 130
}

trap cleanup EXIT
trap on_signal INT TERM

start_server() {
	local wrap=() start old
	mkdir -p -- "$WINE_PREFIX"
	export WINEPREFIX="$WINE_PREFIX" WINEARCH=win64
	export WINEDEBUG="${WINEDEBUG:--all}"
	if [[ -z "${DISPLAY:-}" && -z "${WAYLAND_DISPLAY:-}" ]]; then
		if command -v xvfb-run >/dev/null 2>&1; then
			wrap=(xvfb-run -a)
		else
			die "sem DISPLAY: o server.exe abre uma janela MFC. Rode num desktop ou instale o xvfb."
		fi
	fi
	if [[ -f "$RUNTIME_DIR/server.pid" ]]; then
		old="$(cat -- "$RUNTIME_DIR/server.pid" 2>/dev/null || true)"
		if [[ "$old" =~ ^[0-9]+$ ]] && kill -0 "$old" 2>/dev/null; then
			die "já existe uma instância deste runtime rodando (pid $old); use --stop antes"
		fi
	fi
	rm -f -- "$RUNTIME_DIR/stop.now"
	echo "Subindo servidor C++ (Wine) em $RUNTIME_DIR ..."
	(
		cd -- "$RUNTIME_DIR"
		exec "${wrap[@]}" "$WINE_CMD" ./server.exe >"$RUNTIME_DIR/wine-console.log" 2>&1
	) &
	SERVER_PID=$!
	echo "$SERVER_PID" >"$RUNTIME_DIR/server.pid"
	start=$SECONDS
	while ((SECONDS - start < READY_TIMEOUT)); do
		if port_open "$GAME_PORT" && port_open "$BRIDGE_PORT"; then
			return 0
		fi
		if ! kill -0 "$SERVER_PID" 2>/dev/null; then
			echo "erro: server.exe encerrou durante a inicialização; últimas linhas:" >&2
			tail -n 20 -- "$RUNTIME_DIR/wine-console.log" >&2 || true
			exit 1
		fi
		sleep 1
	done
	echo "erro: servidor C++ não abriu as portas em ${READY_TIMEOUT}s; veja $RUNTIME_DIR/wine-console.log" >&2
	exit 1
}

launch_site() {
	(
		cd -- "$REPO_ROOT"
		exec env PT_GAME_PORTS="$GAME_PORT" PYTHONUNBUFFERED=1 \
			"$PYTHON_CMD" "$WEB_SERVE" "$SITE_PORT" "$REPO_ROOT" >>"$RUNTIME_DIR/serve.log" 2>&1
	) &
	SITE_PID=$!
	echo "$SITE_PID" >"$RUNTIME_DIR/site.pid"
}

start_site() {
	local start
	echo "Subindo cliente web em http://127.0.0.1:$SITE_PORT/ ..."
	: >"$RUNTIME_DIR/serve.log"
	launch_site
	start=$SECONDS
	while ((SECONDS - start < 30)); do
		if "$PYTHON_CMD" - "$SITE_PORT" >/dev/null 2>&1 <<'PY'
import sys, urllib.request
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    with opener.open(f"http://127.0.0.1:{sys.argv[1]}/version.txt", timeout=2) as r:
        raise SystemExit(0 if r.status == 200 else 1)
except Exception:
    raise SystemExit(1)
PY
		then
			return 0
		fi
		if ! kill -0 "$SITE_PID" 2>/dev/null; then
			echo "erro: serve.py encerrou durante a inicialização; últimas linhas:" >&2
			tail -n 20 -- "$RUNTIME_DIR/serve.log" >&2 || true
			exit 1
		fi
		sleep 0.5
	done
	echo "erro: cliente web não respondeu em 30s; veja $RUNTIME_DIR/serve.log" >&2
	exit 1
}

start_server
if ((NO_WEB == 0)); then
	start_site
fi

echo
echo "Servidor C++ legado (Wine) pronto:"
echo "  runtime:            $RUNTIME_DIR"
echo "  DataServer isolado: $RUNTIME_DIR/DataServer"
echo "  jogo:               127.0.0.1:$GAME_PORT (bridge nativo: 127.0.0.1:$BRIDGE_PORT)"
if ((NO_WEB == 0)); then
	echo "  cliente web:        http://127.0.0.1:$SITE_PORT/"
	echo "  logs:               $RUNTIME_DIR/wine-console.log, $RUNTIME_DIR/serve.log"
else
	echo "  logs:               $RUNTIME_DIR/wine-console.log"
fi
echo "Ctrl+C para encerrar."
echo

while kill -0 "$SERVER_PID" 2>/dev/null; do
	if [[ -n "$SITE_PID" ]] && ! kill -0 "$SITE_PID" 2>/dev/null; then
		# only the page and its downloads: the game server must not go down with it
		echo "serve.py encerrou; subindo de novo (veja $RUNTIME_DIR/serve.log)" >&2
		sleep 2
		launch_site
	fi
	sleep 1
done

echo "erro: server.exe encerrou; veja $RUNTIME_DIR/wine-console.log" >&2
exit 1
