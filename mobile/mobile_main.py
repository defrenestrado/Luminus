"""Servidor HTTP local do Luminus no modo celular.

Roda dentro do APK (serious_python) sobre o mesmo motor do PC
(server/main.py + prompts/aux/resolution/llm/db), sem FastAPI/pydantic/numpy.
O app fala com http://127.0.0.1:5111 o mesmo protocolo do servidor do PC.
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import queue
import re
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))


def _bootstrap_paths():
    shim = os.path.join(HERE, "shim")
    candidates = [shim, HERE, os.path.join(os.path.dirname(HERE), "server")]
    for path in reversed(candidates):
        if os.path.isdir(path) and path not in sys.path:
            sys.path.insert(0, path)


_bootstrap_paths()

# ---- defaults do modo celular (o app pode sobrescrever via ambiente) ------
os.environ.setdefault("LUMINUS_MOBILE", "1")
os.environ.setdefault("LUMINUS_DEEPSEEK_FORCE", "1")
os.environ.setdefault("LUMINUS_DEEPSEEK_MODEL", "deepseek-flash")
os.environ.setdefault("LUMINUS_DEEPSEEK_THINKING", "0")
os.environ.setdefault("LUMINUS_REQUIRE_ADMIN_KEY", "0")
os.environ.setdefault("LUMINUS_RAG", "0")
os.environ.setdefault("LUMINUS_PLANNER_MODE", "conditional")
os.environ.setdefault("LUMINUS_SUMMARIZE_AUTO", "1")
os.environ.setdefault("LUMINUS_DB", os.path.join(os.getcwd(), "data.db"))
os.environ.setdefault("LUMINUS_ART_DIR", os.path.join(os.getcwd(), "art"))
os.environ.setdefault("LUMINUS_API_PORT", "5111")
os.environ.setdefault("LUMINUS_MOBILE_HOST", "127.0.0.1")

MOBILE_HOST = os.environ.get("LUMINUS_MOBILE_HOST", "127.0.0.1")
MOBILE_PORT = int(os.environ.get("LUMINUS_API_PORT", "5111"))

import main as srv  # noqa: E402  (precisa vir depois dos defaults)
import db  # noqa: E402
import llm  # noqa: E402
import sync  # noqa: E402

ART_DIR = os.path.abspath(srv.art.ART_DIR)

# Rotas que dependem de GPU/Pillow/processos do PC e ficam desligadas aqui.
_DISABLED = [
    (re.compile(r"^/api/tts$"), "voz do servidor"),
    (re.compile(r"^/api/art(?:/.*)?$"), "estudio de arte"),
    (re.compile(r"^/api/assets(?:/.*)?$"), "galeria de midia"),
    (re.compile(r"^/api/sessions/\d+/(?:scene|video)$"), "imagem/video de cena"),
    (re.compile(r"^/api/characters/\d+/(?:portraits|visual|avatar)$"), "retrato"),
    (re.compile(r"^/api/stories/\d+/(?:cover|scene-image)$"), "capa/cena"),
    (re.compile(r"^/api/assist(?:/.*)?$"), "assistente de ficha"),
    (re.compile(r"^/api/assistant(?:/.*)?$"), "Luxile"),
    (re.compile(r"^/api/warmup$"), "warmup de modelos locais"),
    (re.compile(r"^/api/gpu(?:/.*)?$"), "controle de GPUs"),
]


def _disabled_capability(path):
    for pattern, label in _DISABLED:
        if pattern.match(path):
            return label
    return None


def _mobile_health():
    return {
        "status": "ok",
        "mobile": True,
        "ollama": False,
        "default_model": srv.DEFAULT_MODEL,
        "configured_model": srv.DEFAULT_MODEL,
        "active_model": srv._active_main_model,
        "active_num_ctx": srv._active_num_ctx,
        "active_tier": "deepseek",
        "fallback_model": "",
        "utility_available": False,
        "deepseek": llm.deepseek_status(),
        "npc_forge": srv.npc_forge.status(),
        "planner": {
            "enabled": srv.PLANNER_ENABLED,
            "mode": srv.PLANNER_MODE,
            "every": srv.PLANNER_EVERY,
            "timeout": srv.PLANNER_TIMEOUT,
        },
        "summarize": {
            "auto": srv.SUMMARIZE_AUTO,
            "after_messages": srv.SUMMARIZE_AFTER,
        },
        "metrics": srv.metrics.snapshot(),
        "models": [],
        "gpu": None,
        "art": srv.art.status(),
        "warmup": {"running": False, "models": []},
        "capabilities": {
            "mobile": True,
            "art": False,
            "video": False,
            "tts": False,
            "native_tts": True,
            "assistant": False,
            "images": True,
        },
    }


def _make_request(method, path, query_string, headers, body):
    from fastapi import Request

    return Request(method, path, query_string, headers, body)


async def _pump_iterator(iterator, q):
    try:
        if hasattr(iterator, "__aiter__"):
            async for chunk in iterator:
                q.put(chunk)
        else:
            for chunk in iterator:
                q.put(chunk)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        q.put(("__stream_error__", str(exc)))
    finally:
        q.put(None)


class _LoopThread:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(
            target=self._run, name="luminus-asyncio", daemon=True
        )
        self.thread.start()

    def _run(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def call(self, coro, timeout=None):
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        return fut.result(timeout=timeout)


LOOP = None


def _json_error(handler, status, detail, extra=None):
    payload = {"detail": detail}
    if extra:
        payload.update(extra)
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    _cors(handler)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)


def _json_ok(handler, payload, status=200):
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    _cors(handler)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)


def _cors(handler):
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Access-Control-Allow-Methods", "GET,POST,PUT,PATCH,DELETE,OPTIONS")
    handler.send_header("Access-Control-Allow-Headers", "*")


def _serve_static_art(handler, path):
    rel = unquote(path[len("/art/"):])
    full = os.path.abspath(os.path.join(ART_DIR, rel))
    if not full.startswith(ART_DIR + os.sep) or not os.path.isfile(full):
        _json_error(handler, 404, "arquivo nao encontrado")
        return
    try:
        size = os.path.getsize(full)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        handler.send_response(200)
        _cors(handler)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Content-Length", str(size))
        handler.send_header("Cache-Control", "public, max-age=3600")
        handler.end_headers()
        with open(full, "rb") as fh:
            while True:
                chunk = fh.read(64 * 1024)
                if not chunk:
                    break
                handler.wfile.write(chunk)
    except (BrokenPipeError, ConnectionResetError):
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "LuminusMobile/1.0"

    def log_message(self, fmt, *args):  # noqa: A003
        pass

    def _read_body(self):
        try:
            length = int(self.headers.get("content-length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return b""
        return self.rfile.read(length)

    def _handle(self):
        split = urlsplit(self.path)
        path = split.path or "/"
        method = self.command.upper()

        if method == "OPTIONS":
            self.send_response(204)
            _cors(self)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if method == "GET" and path.startswith("/art/"):
            _serve_static_art(self, path)
            return

        if path == "/api/health" and method == "GET":
            raw = json.dumps(_mobile_health(), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            _cors(self)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if path == "/api/voices" and method == "GET":
            payload = {"voices": [], "default": "android", "mobile": True}
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            _cors(self)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        cap = _disabled_capability(path)
        if cap:
            _json_error(
                self,
                503,
                f"{cap} indisponivel no modo celular",
                {"mobile": True, "capability": cap},
            )
            return

        body = self._read_body()
        if path == "/api/sync/status" and method == "GET":
            conn = db.connect()
            try:
                _json_ok(self, sync.status(conn))
            except Exception as exc:  # noqa: BLE001
                _json_error(self, 500, f"sync: {exc}")
            finally:
                conn.close()
            return

        if path == "/api/sync/pull" and method == "POST":
            try:
                data = json.loads(body.decode("utf-8")) if body else {}
                pc_url = str(data.get("pc_url") or "").strip()
                if not pc_url:
                    raise ValueError("pc_url obrigatorio")
                res = sync.pull_from_pc(
                    pc_url,
                    str(data.get("admin_key") or ""),
                    ART_DIR,
                )
                _json_ok(self, res)
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                _json_error(self, 502, f"falha ao puxar do PC: {exc}")
            return

        if path == "/api/sync/push_to_pc" and method == "POST":
            try:
                data = json.loads(body.decode("utf-8")) if body else {}
                pc_url = str(data.get("pc_url") or "").strip()
                if not pc_url:
                    raise ValueError("pc_url obrigatorio")
                res = sync.push_to_pc(
                    pc_url,
                    str(data.get("admin_key") or ""),
                    ART_DIR,
                )
                _json_ok(self, res)
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                _json_error(self, 502, f"falha ao enviar ao PC: {exc}")
            return

        request = _make_request(
            method,
            path,
            split.query,
            dict(self.headers.items()),
            body,
        )
        try:
            response = LOOP.call(srv.app.dispatch(request))
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            _json_error(self, 500, f"erro interno: {exc}")
            return

        try:
            if hasattr(response, "body_iterator"):
                self.send_response(response.status_code)
                _cors(self)
                for key, value in (response.headers or {}).items():
                    if key.lower() not in ("content-length", "connection", "transfer-encoding"):
                        self.send_header(key, value)
                if not any(
                    k.lower() == "content-type"
                    for k in (response.headers or {})
                ) and getattr(response, "media_type", None):
                    self.send_header("Content-Type", response.media_type)
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                q: queue.Queue = queue.Queue()
                fut = asyncio.run_coroutine_threadsafe(
                    _pump_iterator(response.body_iterator, q), LOOP.loop
                )
                while True:
                    item = q.get()
                    if item is None:
                        break
                    if (
                        isinstance(item, tuple)
                        and len(item) == 2
                        and item[0] == "__stream_error__"
                    ):
                        err = json.dumps(
                            {"error": item[1]}, ensure_ascii=False
                        ) + "\n"
                        try:
                            self.wfile.write(err.encode("utf-8"))
                            self.wfile.flush()
                        except OSError:
                            pass
                        break
                    data = item.encode("utf-8") if isinstance(item, str) else bytes(item)
                    try:
                        self.wfile.write(data)
                        self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError):
                        break
                try:
                    fut.result(timeout=5)
                except Exception:  # noqa: BLE001
                    pass
                return

            raw = response.body or b""
            self.send_response(response.status_code)
            _cors(self)
            for key, value in (response.headers or {}).items():
                if key.lower() not in ("content-length", "connection", "transfer-encoding"):
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            if method != "HEAD" and raw:
                self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_GET = _handle
    do_POST = _handle
    do_PUT = _handle
    do_PATCH = _handle
    do_DELETE = _handle
    do_OPTIONS = _handle
    do_HEAD = _handle


def serve():
    global LOOP
    os.makedirs(ART_DIR, exist_ok=True)
    db.init()
    if llm.force_deepseek():
        llm.set_utility_available(False)
    LOOP = _LoopThread()
    httpd = ThreadingHTTPServer((MOBILE_HOST, MOBILE_PORT), Handler)
    httpd.daemon_threads = True
    print(
        f"[mobile] Luminus modo celular em http://{MOBILE_HOST}:{MOBILE_PORT} "
        f"(db={os.environ.get('LUMINUS_DB')}, deepseek="
        f"{'ok' if os.environ.get('DEEPSEEK_API_KEY') else 'sem chave'})",
        flush=True,
    )
    try:
        httpd.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    serve()
