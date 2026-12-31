"""Local web server for the browser build.

Serves web\\out (the page, game.js, game.wasm, data_manifest.txt) and the game
data folder PristonWeb\\game under /data/. Sends the two headers browsers require
before they allow threads (SharedArrayBuffer): Cross-Origin-Opener-Policy and
Cross-Origin-Embedder-Policy.

Usage: python web\\serve.py [port] [folder]     (defaults: 8080, web\\out)
Then open http://localhost:8080/
A folder made by web\\make_site.py (with its own data\\ folder) can be served too.

/ws.ashx is the same WebSocket bridge as the IIS one (web\\site\\ws.ashx): with
config.js serverUrl 'ws.ashx' the game connects through it to server.exe on this
computer (ports in PT_GAME_PORTS, default 10007).

Only the page's own files (top level of the folder, ROOT_TYPES) and /data/ are
served. POSTed crash reports are kept in <folder>\\crash-reports (never served).
Limits: PT_MAX_CONN connections, PT_MAX_BRIDGE of them game WebSockets.
"""
import base64, hashlib, http.server, os, re, socket, stat, struct, sys, threading, time, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
root = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, 'out')
# [project]/game, when the install has it, is the complete data tree; root/data may
# hold only a part of it (fonts), which made every other file a 404.
data = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'game')
if not os.path.isdir(data):
    data = os.path.join(root, 'data')
GAME_PORTS = set(int(p) for p in os.environ.get('PT_GAME_PORTS', '10007').split(','))

# what the site folder gives out: these file types at its top level, and /data/ (game files)
ROOT_TYPES = ('.html', '.js', '.wasm', '.txt', '.pack', '.ico', '.png')
# never from /data/: the server's settings as JSON (admin password) and saves
PRIVATE_DATA = {'config-json', 'savedata'}
try:        # solo mode (config.js serverUrl '') runs the offline server in the browser: it reads data/server/
    with open(os.path.join(root, 'config.js'), encoding='utf-8', errors='replace') as fp:
        solo = re.search(r"serverUrl:\s*''", fp.read()) is not None
except OSError:
    solo = False
if not solo:
    PRIVATE_DATA.add('server')

slots = threading.BoundedSemaphore(int(os.environ.get('PT_MAX_CONN', '1000')))
bridges = threading.BoundedSemaphore(int(os.environ.get('PT_MAX_BRIDGE', '300')))
MAX_FRAME = 1 << 20             # the game's packets are a few KB
CRASH_DIR = os.path.join(root, 'crash-reports')
LOG_MAX = 20 << 20

# content hash of a data file, as in data_manifest.txt (web\make_manifest.py): web\sw.js
# only stores a download under the manifest's hash when the two agree
_hashes = {}
def data_hash(path, st):
    sig = (st.st_mtime_ns, st.st_size)
    got = _hashes.get(path)
    if not got or got[0] != sig:
        h = hashlib.blake2b(digest_size=8)
        with open(path, 'rb') as fp:
            for chunk in iter(lambda: fp.read(1 << 20), b''):
                h.update(chunk)
        got = _hashes[path] = (sig, h.hexdigest())
    return got[1]

# Order in which the game asks for data files (input for web\make_pack.py, which
# bundles the start-up files into one download).
ACCESS_LOG = os.path.join(root, 'data_access.log')
_seen = set()
_lock = threading.Lock()

REQUEST_LOG = os.path.join(root, 'data_requests.log')     # every request, with time (progress/debugging)

def record_access(rel):
    rel = rel.replace('\\', '/')
    with _lock:
        append_log(REQUEST_LOG, '%s %s\n' % (time.strftime('%H:%M:%S'), rel))
        if rel in _seen:
            return
        _seen.add(rel)
        append_log(ACCESS_LOG, rel + '\n')

def append_log(name, line):
    try:        # a log that cannot be written must not fail the download
        with open(name, 'a', encoding='utf-8') as fp:
            if fp.tell() > LOG_MAX:
                fp.truncate(0)          # in place: the folder itself may be read-only
            fp.write(line)
    except OSError:
        pass

class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'          # keep connections open: the game fetches thousands of files
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.wasm': 'application/wasm', '.js': 'text/javascript'}
    timeout = 120                          # idle or stalled connections are closed (not the WebSockets)
    disable_nagle_algorithm = True         # game packets are small: send each at once
    pt_hash = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=root, **kwargs)

    def translate_path(self, path):
        p = urllib.parse.unquote(urllib.parse.urlsplit(path).path)
        missing = os.path.join(data, '__invalid__')
        if '\0' in p:
            return missing
        if p.startswith('/data/'):
            rel = os.path.normpath(p[len('/data/'):]).lstrip('\\/')
            if rel.startswith('..') or rel.split(os.sep)[0].lower() in PRIVATE_DATA:
                return missing
            return os.path.join(data, rel)
        name = p[1:]
        if name and (name.startswith('.') or '/' in name or '\\' in name or not name.lower().endswith(ROOT_TYPES)):
            return missing
        return os.path.join(root, name)

    def list_directory(self, path):
        self.send_error(404, 'File not found')

    def send_head(self):
        """Serve <file>.br or <file>.gz (made ahead of time) to browsers that accept
        them. Game data files have theirs in a tree of their own, data-gz
        (web\\gzip_data.py, web\\brotli_data.js)."""
        self.pt_hash = None
        path = self.translate_path(self.path)
        packed_path = path + '.gz'
        accepted = [e.split(';')[0].strip() for e in self.headers.get('Accept-Encoding', '').split(',')]
        try:
            plain = os.stat(path)
        except OSError:
            return super().send_head()
        if self.path.startswith('/data/') and stat.S_ISREG(plain.st_mode):
            rel = os.path.relpath(path, data)
            record_access(rel)
            packed_path = os.path.join(root, 'data-gz', rel + '.gz')
            try:
                self.pt_hash = data_hash(path, plain)
            except OSError:
                pass
        # "not modified" only for the very same time: a rolled back file is older, not current
        since = self.headers.get('If-Modified-Since')
        if since and since != self.date_time_string(plain.st_mtime):
            del self.headers['If-Modified-Since']
        packed = None
        # brotli first. Each copy carries the exact time of the file it was made from,
        # so a file replaced (or rolled back) since then is never sent from it
        for coding, name in (('br', packed_path[:-3] + '.br'), ('gzip', packed_path)):
            if coding not in accepted:
                continue
            try:
                st = os.stat(name)
            except OSError:
                continue
            if int(st.st_mtime) == int(plain.st_mtime):
                packed, packed_path = st, name
                break
        if packed is None:
            return super().send_head()
        modified = self.date_time_string(packed.st_mtime)
        if self.headers.get('If-Modified-Since') == modified:
            self.send_response(304)
            self.end_headers()
            return None
        body = open(packed_path, 'rb')
        self.send_response(200)
        self.send_header('Content-type', self.guess_type(path))
        self.send_header('Content-Encoding', coding)
        self.send_header('Vary', 'Accept-Encoding')
        self.send_header('Content-Length', str(packed.st_size))
        self.send_header('X-PT-Size', str(plain.st_size))   # for progress bars
        self.send_header('Last-Modified', modified)
        self.end_headers()
        return body

    def do_GET(self):
        if urllib.parse.urlsplit(self.path).path.lower() == '/ws.ashx':
            return self.bridge()
        return super().do_GET()

    # crash and hang reports (web\progress.js, web\ptwin\src\ptwin_kernel.cpp; IIS: crash-report.ashx)
    def do_POST(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path.lower() != '/crash-report.ashx':
            self.send_error(404); return
        try:
            n = int(self.headers.get('Content-Length', ''))
        except ValueError:
            n = 0
        if not 0 < n <= 1 << 20:
            self.send_error(413); return
        body = self.rfile.read(n)
        kind = re.sub('[^a-zA-Z0-9-]', '', urllib.parse.parse_qs(u.query).get('kind', [''])[0])[:24] or 'report'
        try:
            os.makedirs(CRASH_DIR, exist_ok=True)
            for old in sorted(os.listdir(CRASH_DIR))[:-499]:       # the names start with the time: the oldest go
                try:
                    os.unlink(os.path.join(CRASH_DIR, old))
                except FileNotFoundError:       # another report's request took it
                    pass
            name = '%s-%s-%s.txt' % (time.strftime('%Y%m%d-%H%M%S'), kind, os.urandom(3).hex())
            with open(os.path.join(CRASH_DIR, name), 'xb') as fp:
                fp.write(('browser %s\n\n' % self.headers.get('User-Agent', '?')).encode('utf-8', 'replace') + body)
        except OSError:
            self.send_error(507); return
        self.send_response(204)
        self.end_headers()

    # WebSocket <-> TCP to server.exe (binary messages carry the raw stream)
    def bridge(self):
        if os.environ.get('PT_BRIDGE_DEBUG'):
            sys.stderr.write('bridge request:\n%s\n' % self.headers)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        key = self.headers.get('Sec-WebSocket-Key')
        try:
            game_port = int(q.get('port', ['0'])[0])
        except ValueError:
            game_port = 0
        if not key or self.headers.get('Upgrade', '').lower() != 'websocket':
            self.send_error(400, 'WebSocket only'); return
        if game_port not in GAME_PORTS:
            self.send_error(403, 'port not allowed'); return
        if not bridges.acquire(blocking=False):
            self.send_error(503, 'too many connections'); return
        try:
            self.relay(key, game_port)
        finally:
            bridges.release()

    def relay(self, key, game_port):
        try:
            tcp = socket.create_connection(('127.0.0.1', game_port), timeout=5)
            tcp.settimeout(None)
            tcp.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            self.send_error(502, 'game server not running'); return
        accept = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        self.send_response(101, 'Switching Protocols')
        self.send_header('Upgrade', 'websocket')
        self.send_header('Connection', 'Upgrade')
        self.send_header('Sec-WebSocket-Accept', accept)
        super().end_headers()
        self.close_connection = True
        ws = self.connection
        ws.settimeout(None)
        lock = threading.Lock()

        def send_frame(op, payload):
            n = len(payload)
            hdr = bytes([0x80 | op]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack('>H', n) if n < 65536
                                         else bytes([127]) + struct.pack('>Q', n))
            with lock:
                ws.sendall(hdr + payload)

        def read_exact(n):
            out = bytearray()
            while len(out) < n:
                chunk = rf.read(n - len(out))
                if not chunk:
                    raise EOFError
                out.extend(chunk)
            return bytes(out)

        def tcp_to_ws():
            try:
                while True:
                    d = tcp.recv(65536)
                    if not d: break
                    send_frame(2, d)
            except OSError:
                pass
            try: send_frame(8, b'')
            except OSError: pass
            try: ws.shutdown(socket.SHUT_RDWR)
            except OSError: pass

        # A player whose connection vanished (network gone, computer asleep) never closes it, and
        # the character stayed in the game. Browsers answer a ping by themselves, also in a
        # hidden tab: 90 s without a frame and nobody is there.
        seen = [time.monotonic()]
        closed = threading.Event()

        def watch():
            while not closed.wait(30):
                if time.monotonic() - seen[0] > 90:
                    try: ws.shutdown(socket.SHUT_RDWR)
                    except OSError: pass
                    return
                if lock.acquire(blocking=False):        # held: data is being sent, no ping needed
                    try: ws.send(b'\x89\x00', getattr(socket, 'MSG_DONTWAIT', 0))
                    except OSError: pass
                    finally: lock.release()

        t = threading.Thread(target=tcp_to_ws, daemon=True)
        t.start()
        threading.Thread(target=watch, daemon=True).start()
        rf = self.rfile
        try:
            while True:
                h = read_exact(2)
                op, n = h[0] & 0x0F, h[1] & 0x7F
                if n == 126: n = struct.unpack('>H', read_exact(2))[0]
                elif n == 127: n = struct.unpack('>Q', read_exact(8))[0]
                if n > MAX_FRAME: break
                mask = read_exact(4) if h[1] & 0x80 else None
                p = read_exact(n) if n else b''
                seen[0] = time.monotonic()
                if mask and p:          # XOR the whole frame as one number: a byte loop stalls every thread
                    p = (int.from_bytes(p, 'big') ^ int.from_bytes((mask * (n // 4 + 1))[:n], 'big')).to_bytes(n, 'big')
                if op == 8: break
                if op == 9: send_frame(10, p); continue
                if op in (0, 1, 2) and p: tcp.sendall(p)
        except (OSError, EOFError):
            pass
        closed.set()
        try: tcp.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        tcp.close()
        t.join(5)

    def end_headers(self):
        self.send_header('Cross-Origin-Opener-Policy', 'same-origin')
        self.send_header('Cross-Origin-Embedder-Policy', 'require-corp')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Cache-Control', 'no-cache')
        if self.pt_hash:
            self.send_header('X-PT-Hash', self.pt_hash)
        super().end_headers()

    def log_message(self, fmt, *args):
        # (self.path: the "code 404" line of a missing data file does not name it)
        if '/data/' not in (str(args[0]) if args else '') and not getattr(self, 'path', '').startswith('/data/'):
            super().log_message(fmt, *args)

class LoopbackServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    # one thread per connection, up to PT_MAX_CONN; more are closed at once
    def process_request(self, request, client_address):
        if not slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            slots.release()

class LoopbackServer6(LoopbackServer):
    address_family = socket.AF_INET6

# PT_TLS_CERT / PT_TLS_KEY (PEM files): serve https:// and wss:// - for testing the
# shared server like the real site (some security software breaks plain ws://)
tls = None
if os.environ.get('PT_TLS_CERT'):
    import ssl
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(os.environ['PT_TLS_CERT'], os.environ.get('PT_TLS_KEY'))

def start(srv):
    if tls:
        # the handshake happens in the connection's own thread, not in accept
        srv.socket = tls.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
    return srv

# "localhost" may mean ::1 or 127.0.0.1: answer on both (this computer only)
print('serving %s (+ game data %s at /data/) on %s://localhost:%d/' % (root, data, 'https' if tls else 'http', port))
try:
    s6 = start(LoopbackServer6(('::1', port), Handler))
    threading.Thread(target=s6.serve_forever, daemon=True).start()
except OSError:
    pass
start(LoopbackServer(('127.0.0.1', port), Handler)).serve_forever()
