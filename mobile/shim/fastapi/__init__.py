"""Shim minimo de FastAPI para o servidor movel do Luminus.

Implementa o subconjunto usado por server/main.py: decorators de rota,
Request, HTTPException, Header, middleware http, StaticFiles e respostas.
O adaptador HTTP (mobile_main.py) chama app.dispatch(request).
"""

from __future__ import annotations

import inspect
import json
import re
import types
import typing
from urllib.parse import parse_qs

from .responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
    StreamingResponse,
)


class HTTPException(Exception):
    def __init__(self, status_code: int, detail: str = ""):
        super().__init__(detail)
        self.status_code = int(status_code)
        self.detail = detail


class _HeaderMarker:
    def __init__(self, default=None):
        self.default = default


def Header(default=None, **kwargs):
    return _HeaderMarker(default=default)


class _URL:
    def __init__(self, path):
        self.path = path


class Request:
    def __init__(self, method, path, query_string="", headers=None, body=b""):
        self.method = method.upper()
        self.scope = {}
        self.url = _URL(path)
        self.headers = _Headers(headers or {})
        self._body = body or b""
        self._query = parse_qs(query_string or "", keep_blank_values=True)
        self.query_params = _QueryParams(self._query)

    async def body(self):
        return self._body

    async def json(self):
        if not self._body:
            return {}
        return json.loads(self._body.decode("utf-8"))


class _Headers:
    def __init__(self, data):
        self._data = {str(k).lower(): str(v) for k, v in dict(data).items()}

    def get(self, key, default=None):
        return self._data.get(str(key).lower(), default)

    def __getitem__(self, key):
        return self._data[str(key).lower()]

    def __contains__(self, key):
        return str(key).lower() in self._data

    def items(self):
        return self._data.items()


class _QueryParams:
    def __init__(self, parsed):
        self._parsed = parsed

    def get(self, key, default=None):
        values = self._parsed.get(key)
        if not values:
            return default
        return values[0]

    def getlist(self, key):
        return list(self._parsed.get(key, []))

    def __contains__(self, key):
        return key in self._parsed


def _path_regex(path: str):
    names = []

    def repl(match):
        name = match.group(1)
        names.append(name)
        return f"(?P<{name}>[^/]+)"

    pattern = re.sub(r"\{([^}:]+)(?::[^}]+)?\}", repl, path)
    return re.compile("^" + pattern + "$"), names


def _unwrap_optional(annotation):
    origin = typing.get_origin(annotation)
    if origin is typing.Union or origin is types.UnionType:
        args = [a for a in typing.get_args(annotation) if a is not type(None)]
        if len(args) == 1:
            return args[0]
    return annotation


def _is_model(annotation):
    annotation = _unwrap_optional(annotation)
    return (
        inspect.isclass(annotation)
        and hasattr(annotation, "model_dump")
        and annotation.__name__ != "Request"
    )


def _is_request(annotation):
    return inspect.isclass(annotation) and issubclass(annotation, Request)


def _parse_scalar(raw, annotation):
    if raw is None:
        return None
    annotation = _unwrap_optional(annotation)
    if annotation is int:
        return int(raw)
    if annotation is float:
        return float(raw)
    if annotation is bool:
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in ("1", "true", "on", "yes")
    if annotation is str or annotation is inspect.Parameter.empty:
        return raw
    return raw


def _convert_path(raw, annotation):
    value = _parse_scalar(raw, annotation)
    return value


class _Route:
    def __init__(self, path, methods, endpoint):
        self.path = path
        self.methods = {m.upper() for m in methods}
        self.endpoint = endpoint
        self.regex, self.path_names = _path_regex(path)
        self.signature = inspect.signature(endpoint)
        self.is_async = inspect.iscoroutinefunction(endpoint)


class FastAPI:
    def __init__(self, title="", version="", lifespan=None, **kwargs):
        self.title = title
        self.version = version
        self.lifespan = lifespan
        self.routes = []
        self.middlewares = []
        self.http_middleware = None
        self.mounts = []

    # ---- registro de rotas -------------------------------------------------
    def add_api_route(self, path, endpoint, methods=("GET",), **kwargs):
        self.routes.append(_Route(path, methods, endpoint))
        return endpoint

    def get(self, path, **kwargs):
        return lambda fn: self.add_api_route(path, fn, ("GET",))

    def post(self, path, **kwargs):
        return lambda fn: self.add_api_route(path, fn, ("POST",))

    def put(self, path, **kwargs):
        return lambda fn: self.add_api_route(path, fn, ("PUT",))

    def patch(self, path, **kwargs):
        return lambda fn: self.add_api_route(path, fn, ("PATCH",))

    def delete(self, path, **kwargs):
        return lambda fn: self.add_api_route(path, fn, ("DELETE",))

    def add_middleware(self, cls, **kwargs):
        self.middlewares.append((cls, kwargs))

    def middleware(self, kind="http"):
        def decorate(fn):
            self.http_middleware = fn
            return fn

        return decorate

    def mount(self, path, app, name=None):
        self.mounts.append((path, app, name))

    def on_event(self, event):
        return lambda fn: fn

    # ---- despacho ----------------------------------------------------------
    async def _call_route(self, route, request):
        path_params = route.regex.match(request.url.path)
        if not path_params:
            raise HTTPException(404, "Not Found")
        path_values = path_params.groupdict()
        kwargs = {}
        body_loaded = False
        body_data = None
        for name, param in route.signature.parameters.items():
            annotation = param.annotation
            if _is_request(annotation) or name in ("request", "req"):
                kwargs[name] = request
                continue
            if name in path_values:
                kwargs[name] = _convert_path(path_values[name], annotation)
                continue
            if isinstance(param.default, _HeaderMarker):
                header_name = name.replace("_", "-")
                raw = request.headers.get(header_name, param.default.default)
                kwargs[name] = _parse_scalar(raw, annotation)
                continue
            if _is_model(annotation):
                if not body_loaded:
                    try:
                        body_data = await request.json()
                    except Exception:
                        body_data = {}
                    body_loaded = True
                if not isinstance(body_data, dict):
                    body_data = {}
                model_cls = _unwrap_optional(annotation)
                kwargs[name] = model_cls(**body_data)
                continue
            if name in request.query_params:
                kwargs[name] = _parse_scalar(
                    request.query_params.get(name), annotation
                )
                continue
            if param.default is not inspect.Parameter.empty:
                kwargs[name] = param.default
                continue
            kwargs[name] = None
        result = route.endpoint(**kwargs)
        if inspect.isawaitable(result):
            result = await result
        return result

    async def _route_or_error(self, request):
        for route in self.routes:
            if request.method in route.methods and route.regex.match(
                request.url.path
            ):
                result = await self._call_route(route, request)
                if isinstance(result, Response):
                    return result
                if result is None:
                    return Response(status_code=204)
                if isinstance(result, (dict, list)):
                    return JSONResponse(result)
                if isinstance(result, str):
                    return PlainTextResponse(result)
                return JSONResponse(result)
        raise HTTPException(404, "Not Found")

    async def dispatch(self, request):
        try:
            if self.http_middleware is not None:
                async def call_next(req):
                    try:
                        return await self._route_or_error(req)
                    except HTTPException as exc:
                        return JSONResponse(
                            {"detail": exc.detail}, status_code=exc.status_code
                        )

                response = await self.http_middleware(request, call_next)
            else:
                response = await self._route_or_error(request)
            return response
        except HTTPException as exc:
            return JSONResponse(
                {"detail": exc.detail}, status_code=exc.status_code
            )
        except Exception as exc:  # noqa: BLE001
            import traceback

            traceback.print_exc()
            return JSONResponse(
                {"detail": f"erro interno: {exc}"}, status_code=500
            )
