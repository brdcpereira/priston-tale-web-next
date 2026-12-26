"""Configura a identidade do git usada nos commits.

Interativo no terminal::

    python3 tools/git_login.py

Pelo navegador (formulário local)::

    python3 tools/git_login.py --browser

Direto::

    python3 tools/git_login.py --name "Seu Nome" --email voce@exemplo.com
"""

from __future__ import annotations

import argparse
import html
import subprocess
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Callable, Sequence

Runner = Callable[..., subprocess.CompletedProcess[str]]
BrowserOpener = Callable[[str], bool]


def validate_identity(name: str, email: str) -> tuple[str, str]:
    name = name.strip()
    email = email.strip()
    if not name:
        raise ValueError("nome do git vazio")
    if not email or "@" not in email:
        raise ValueError("e-mail do git inválido")
    return name, email


def configure(
    name: str,
    email: str,
    *,
    repo: Path = Path("."),
    global_: bool = False,
    runner: Runner = subprocess.run,
) -> tuple[str, str]:
    name, email = validate_identity(name, email)
    scope = "--global" if global_ else "--local"
    for key, value in (("user.name", name), ("user.email", email)):
        runner(
            ["git", "config", scope, key, value],
            cwd=repo,
            check=True,
        )
    return name, email


def render_login_page() -> str:
    return """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>Login do git</title>
<style>
body{font:16px system-ui,sans-serif;max-width:36rem;margin:3rem auto;padding:0 1rem}
label{display:block;margin:.8rem 0 .2rem}
input{width:100%;padding:.5rem;font:inherit}
button{margin-top:1rem;padding:.6rem 1.2rem;font:inherit;cursor:pointer}
</style>
</head>
<body>
<h1>Identidade do git</h1>
<form method="post" action="/login">
<label for="name">Nome</label>
<input id="name" name="name" required autofocus>
<label for="email">E-mail</label>
<input id="email" name="email" type="email" required>
<button type="submit">Salvar sessão</button>
</form>
</body>
</html>
"""


def apply_login_form(
    fields: dict[str, list[str]],
    *,
    repo: Path,
    global_: bool = False,
) -> tuple[tuple[str, str] | None, str]:
    name = (fields.get("name") or [""])[0]
    email = (fields.get("email") or [""])[0]
    try:
        identity = configure(
            name, email, repo=repo, global_=global_
        )
    except (ValueError, subprocess.CalledProcessError) as error:
        return None, f"Falha ao configurar a identidade: {error}"
    scope = "global" if global_ else "local"
    return identity, (
        f"Identidade {scope} salva: {identity[0]} <{identity[1]}>"
    )


def login_via_browser(
    *,
    repo: Path = Path("."),
    global_: bool = False,
    open_browser: BrowserOpener = webbrowser.open,
    timeout: float = 300.0,
) -> tuple[str, str] | None:
    result: list[tuple[str, str]] = []
    messages: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: str) -> None:
            payload = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802
            if self.path not in ("/", "/index.html"):
                self._send(404, "<h1>Não encontrado</h1>")
                return
            self._send(200, render_login_page())

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/login":
                self._send(404, "<h1>Não encontrado</h1>")
                return
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length).decode("utf-8", "replace")
            fields = urllib.parse.parse_qs(raw)
            identity, message = apply_login_form(
                fields, repo=repo, global_=global_
            )
            messages.append(message)
            if identity is not None:
                result.append(identity)
            escaped = html.escape(message)
            self._send(
                200 if identity is not None else 400,
                "<h1>Login do git</h1>"
                f"<p>{escaped}</p>"
                "<p>Pode fechar esta aba.</p>",
            )

        def log_message(
            self, format: str, *args: object
        ) -> None:  # noqa: A002
            return

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{httpd.server_port}/"
    try:
        open_browser(url)
    except Exception:
        pass
    print(f"Abra no navegador: {url}")
    deadline = time.monotonic() + max(1.0, timeout)
    try:
        while not result and time.monotonic() < deadline:
            httpd.timeout = max(0.1, deadline - time.monotonic())
            httpd.handle_request()
    finally:
        httpd.server_close()
    if result:
        return result[0]
    if messages:
        print(messages[-1])
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="git_login.py",
        description="Configura user.name/user.email do git",
    )
    parser.add_argument("--name", default=None, help="nome do autor")
    parser.add_argument("--email", default=None, help="e-mail do autor")
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="repositório a configurar (padrão: diretório atual)",
    )
    parser.add_argument(
        "--global",
        dest="global_",
        action="store_true",
        help="configura no ~/.gitconfig em vez do repositório",
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        help="abre um formulário local no navegador",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=300.0,
        help="segundos de espera no modo navegador",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.browser:
        identity = login_via_browser(
            repo=args.repo,
            global_=args.global_,
            timeout=args.timeout,
        )
        if identity is None:
            print("Nenhuma identidade foi salva.")
            return 1
        return 0
    name = args.name if args.name is not None else input("Nome para o git: ")
    email = (
        args.email
        if args.email is not None
        else input("E-mail para o git: ")
    )
    try:
        name, email = configure(
            name, email, repo=args.repo, global_=args.global_
        )
    except (ValueError, subprocess.CalledProcessError) as error:
        print(f"Falha ao configurar a identidade: {error}")
        return 1
    scope = "global" if args.global_ else "local"
    print(f"Identidade {scope} configurada: {name} <{email}>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
