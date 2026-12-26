"""Small NVIDIA API helper (development only; key comes from the environment).

Reads ``NVIDIA_API_KEY`` (or ``apikey``) from the environment; never stores a
secret in the repository. Only stdlib is used.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from typing import Any

DEFAULT_MODEL = "nvidia/llama-3.1-nemotron-ultra-253b-v1"
DEFAULT_ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
KEY_NAMES = ("NVIDIA_API_KEY", "apikey")
MAX_TOKENS_LIMIT = 8192


class MissingApiKey(RuntimeError):
    """Raised when neither accepted environment variable holds a key."""


def api_key_name(env: Mapping[str, str] | None = None) -> str | None:
    source = os.environ if env is None else env
    for name in KEY_NAMES:
        if (source.get(name) or "").strip():
            return name
    return None


def api_key(env: Mapping[str, str] | None = None) -> str:
    source = os.environ if env is None else env
    name = api_key_name(source)
    if name is None:
        raise MissingApiKey(
            "defina NVIDIA_API_KEY ou apikey no ambiente"
        )
    return str(source[name]).strip()


def build_payload(
    prompt: str,
    *,
    model: str = DEFAULT_MODEL,
    max_tokens: int = 1024,
    thinking: bool = False,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": str(prompt)}],
        "max_tokens": max(1, min(int(max_tokens), MAX_TOKENS_LIMIT)),
    }
    if thinking:
        payload["chat_template_kwargs"] = {"enable_thinking": True}
    return payload


def request_headers(key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def query(
    prompt: str,
    *,
    key: str | None = None,
    opener: Callable[..., Any] = urllib.request.urlopen,
    timeout: float = 120.0,
    model: str = DEFAULT_MODEL,
    max_tokens: int = 1024,
    thinking: bool = False,
    endpoint: str = DEFAULT_ENDPOINT,
) -> str:
    token = api_key() if key is None else key
    if not str(token).strip():
        raise MissingApiKey(
            "defina NVIDIA_API_KEY ou apikey no ambiente"
        )
    payload = build_payload(
        prompt, model=model, max_tokens=max_tokens, thinking=thinking
    )
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=request_headers(str(token).strip()),
        method="POST",
    )
    with opener(request, timeout=timeout) as response:
        raw = response.read()
    data = json.loads(raw.decode("utf-8"))
    choices = data.get("choices") if isinstance(data, dict) else None
    if not isinstance(choices, list) or not choices:
        raise ValueError("NVIDIA API response had no choices")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise ValueError("NVIDIA API response had no message content")
    return content


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tools.nvidia_api",
        description="Consulta opcional à API NVIDIA (chave vem do ambiente)",
    )
    parser.add_argument("prompt", nargs="?", help="texto do prompt")
    parser.add_argument("--check-key", action="store_true", help="só verifica se há chave")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--max-tokens", type=int, default=1024)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--thinking", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    name = api_key_name()
    if args.check_key:
        if name is None:
            print("NVIDIA_API_KEY: missing", file=sys.stderr)
            print("apikey: missing", file=sys.stderr)
            return 2
        print(f"{name}: set")
        return 0
    if not args.prompt:
        print("informe um prompt ou use --check-key", file=sys.stderr)
        return 2
    try:
        answer = query(
            args.prompt,
            timeout=args.timeout,
            model=args.model,
            max_tokens=args.max_tokens,
            thinking=args.thinking,
        )
    except MissingApiKey as error:
        print(f"erro: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError, urllib.error.URLError) as error:
        print(f"erro na consulta NVIDIA: {error}", file=sys.stderr)
        return 1
    print(answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
