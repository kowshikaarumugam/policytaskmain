from __future__ import annotations

import asyncio
import http.cookies
import inspect
import json
import mimetypes
import re
import urllib.parse
from collections.abc import Awaitable, Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class State:
    """Mutable attribute container attached to Starlette.state."""


class MutableHeaders(Mapping[str, str]):
    """Case-insensitive HTTP header container preserving multiple Set-Cookie headers."""

    def __init__(self, initial: Mapping[str, str] | Sequence[tuple[str, str]] | None = None) -> None:
        self._items: list[tuple[str, str]] = []
        if initial is not None:
            pairs = initial.items() if isinstance(initial, Mapping) else initial
            for k, v in pairs:
                self._items.append((str(k), str(v)))

    def get(self, key: str, default: Any = None) -> Any:
        target = key.lower()
        for k, v in reversed(self._items):
            if k.lower() == target:
                return v
        return default

    def getlist(self, key: str) -> list[str]:
        target = key.lower()
        return [v for k, v in self._items if k.lower() == target]

    def __getitem__(self, key: str) -> str:
        val = self.get(key)
        if val is None:
            raise KeyError(key)
        return val

    def __setitem__(self, key: str, value: str) -> None:
        target = key.lower()
        self._items = [(k, v) for k, v in self._items if k.lower() != target]
        self._items.append((str(key), str(value)))

    def append(self, key: str, value: str) -> None:
        self._items.append((str(key), str(value)))

    def __delitem__(self, key: str) -> None:
        target = key.lower()
        self._items = [(k, v) for k, v in self._items if k.lower() != target]

    def __contains__(self, key: object) -> bool:
        if not isinstance(key, str):
            return False
        target = key.lower()
        return any(k.lower() == target for k, _ in self._items)

    def __iter__(self) -> Iterator[str]:
        seen: set[str] = set()
        for k, _ in self._items:
            lk = k.lower()
            if lk not in seen:
                seen.add(lk)
                yield lk

    def __len__(self) -> int:
        return len({k.lower() for k, _ in self._items})

    def raw_items(self) -> list[tuple[str, str]]:
        return list(self._items)


@dataclass(frozen=True)
class Address:
    host: str
    port: int = 0


@dataclass(frozen=True)
class URL:
    path: str
    query: str = ""

    def __str__(self) -> str:
        return f"{self.path}?{self.query}" if self.query else self.path


def _parse_cookies(cookie_header: str) -> dict[str, str]:
    if not cookie_header:
        return {}
    jar: http.cookies.SimpleCookie = http.cookies.SimpleCookie()
    jar.load(cookie_header)
    return {key: morsel.value for key, morsel in jar.items()}


class Request:
    """ASGI HTTP request wrapper compatible with Starlette's Request API."""

    def __init__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
    ) -> None:
        self.scope = scope
        self._receive = receive
        self._body: bytes | None = None
        raw_headers = [
            (k.decode("latin-1"), v.decode("latin-1"))
            for k, v in scope.get("headers", ())
        ]
        self.headers = MutableHeaders(raw_headers)
        self.method: str = str(scope.get("method", "GET")).upper()
        path = str(scope.get("path", "/"))
        raw_qs = scope.get("query_string", b"")
        query_str = raw_qs.decode("latin-1") if isinstance(raw_qs, bytes) else str(raw_qs)
        self.url = URL(path=path, query=query_str)
        self.query_params = dict(urllib.parse.parse_qsl(query_str, keep_blank_values=True))
        self.path_params: dict[str, str] = dict(scope.get("path_params", {}))
        self.cookies: dict[str, str] = _parse_cookies(self.headers.get("cookie", ""))
        client = scope.get("client")
        self.client = Address(host=client[0], port=int(client[1])) if client else Address(host="testclient")
        self.app = scope.get("app")
        self.state = State()

    async def body(self) -> bytes:
        if self._body is not None:
            return self._body
        chunks: list[bytes] = []
        more_body = True
        while more_body:
            message = await self._receive()
            chunks.append(message.get("body", b""))
            more_body = bool(message.get("more_body", False))
        self._body = b"".join(chunks)
        return self._body

    async def json(self) -> Any:
        raw = await self.body()
        return json.loads(raw.decode("utf-8"))


class Response:
    """ASGI HTTP response wrapper compatible with Starlette's Response API."""

    def __init__(
        self,
        content: bytes | str = b"",
        status_code: int = 200,
        headers: Mapping[str, str] | Sequence[tuple[str, str]] | None = None,
        media_type: str | None = None,
    ) -> None:
        self.status_code = int(status_code)
        self.body: bytes = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        self.headers = MutableHeaders(headers)
        if media_type and "content-type" not in self.headers:
            if media_type.startswith("text/") and "charset=" not in media_type:
                self.headers["Content-Type"] = f"{media_type}; charset=utf-8"
            else:
                self.headers["Content-Type"] = media_type
        if "content-length" not in self.headers:
            self.headers["Content-Length"] = str(len(self.body))

    def set_cookie(
        self,
        key: str,
        value: str = "",
        max_age: int | None = None,
        path: str = "/",
        httponly: bool = False,
        secure: bool = False,
        samesite: str | None = "lax",
    ) -> None:
        parts = [f"{key}={value}", f"Path={path}"]
        if max_age is not None:
            parts.append(f"Max-Age={int(max_age)}")
        if httponly:
            parts.append("HttpOnly")
        if secure:
            parts.append("Secure")
        if samesite:
            parts.append(f"SameSite={samesite.capitalize()}")
        self.headers.append("Set-Cookie", "; ".join(parts))

    def delete_cookie(self, key: str, path: str = "/") -> None:
        self.set_cookie(key=key, value="", max_age=0, path=path, httponly=True, samesite="strict")

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        _ = (scope, receive)
        raw_headers = [
            (k.lower().encode("latin-1"), v.encode("latin-1"))
            for k, v in self.headers.raw_items()
        ]
        await send({"type": "http.response.start", "status": self.status_code, "headers": raw_headers})
        await send({"type": "http.response.body", "body": self.body, "more_body": False})


class JSONResponse(Response):
    def __init__(
        self,
        content: Any,
        status_code: int = 200,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        rendered = json.dumps(content, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        super().__init__(
            content=rendered,
            status_code=status_code,
            headers=headers,
            media_type="application/json",
        )


class BaseRoute:
    def matches(self, path: str) -> tuple[bool, dict[str, str]]:
        raise NotImplementedError


class Route(BaseRoute):
    def __init__(
        self,
        path: str,
        endpoint: Callable[..., Any],
        methods: Sequence[str] | None = None,
        name: str | None = None,
    ) -> None:
        self.path = path
        self.endpoint = endpoint
        self.methods = {m.upper() for m in (methods or ["GET"])}
        if "GET" in self.methods:
            self.methods.add("HEAD")
        self.name = name or getattr(endpoint, "__name__", "route")
        pattern = re.sub(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", r"(?P<\1>[^/]+)", path)
        self._regex = re.compile(f"^{pattern}$")

    def matches(self, path: str) -> tuple[bool, dict[str, str]]:
        m = self._regex.match(path)
        if not m:
            return False, {}
        return True, m.groupdict()


class Mount(BaseRoute):
    def __init__(
        self,
        path: str,
        app: Callable[..., Awaitable[Response]] | StaticFiles,
        name: str | None = None,
    ) -> None:
        cleaned = path.rstrip("/") or "/"
        self.path = cleaned
        self.app = app
        self.name = name or "mount"

    def matches(self, path: str) -> tuple[bool, dict[str, str]]:
        if self.path == "/":
            return True, {"subpath": path}
        if path == self.path or path.startswith(self.path + "/"):
            return True, {"subpath": path[len(self.path):] or "/"}
        return False, {}


class StaticFiles:
    """Safe static file responder confined strictly within `directory`."""

    def __init__(self, directory: str | Path, html: bool = False) -> None:
        self.directory = Path(directory).resolve()
        self.html = html

    async def handle(self, request: Request, subpath: str) -> Response:
        if request.method not in {"GET", "HEAD"}:
            return JSONResponse(
                {"error": {"code": "method_not_allowed", "message": "Method not allowed."}},
                status_code=405,
            )
        rel = urllib.parse.unquote(subpath).lstrip("/")
        if not rel and self.html:
            rel = "index.html"
        target = (self.directory / rel).resolve()
        if not target.is_relative_to(self.directory):
            return JSONResponse(
                {"error": {"code": "not_found", "message": "Resource not found."}},
                status_code=404,
            )
        if target.is_dir() and self.html:
            target = (target / "index.html").resolve()
        if not target.is_file() or not target.is_relative_to(self.directory):
            return JSONResponse(
                {"error": {"code": "not_found", "message": "Resource not found."}},
                status_code=404,
            )
        mime, _ = mimetypes.guess_type(str(target))
        content_type = mime or "application/octet-stream"
        data = b"" if request.method == "HEAD" else target.read_bytes()
        return Response(content=data, status_code=200, media_type=content_type)


class BaseHTTPMiddleware:
    def __init__(self, app: Any, **options: Any) -> None:
        self.app = app
        self.options = options

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        return await call_next(request)


@dataclass(frozen=True)
class Middleware:
    cls: type[BaseHTTPMiddleware]
    options: dict[str, Any]

    def __init__(self, cls: type[BaseHTTPMiddleware], **options: Any) -> None:
        object.__setattr__(self, "cls", cls)
        object.__setattr__(self, "options", options)


class Starlette:
    """Minimal ASGI 3.0 router + middleware engine mirroring Starlette's API."""

    def __init__(
        self,
        routes: Sequence[BaseRoute] | None = None,
        middleware: Sequence[Middleware] | None = None,
        exception_handlers: Mapping[type[Exception], Callable[[Request, Exception], Any]] | None = None,
    ) -> None:
        self.routes: list[BaseRoute] = list(routes or [])
        self.middleware_specs: list[Middleware] = list(middleware or [])
        self.exception_handlers: dict[type[Exception], Callable[[Request, Exception], Any]] = dict(
            exception_handlers or {}
        )
        self.state = State()

    async def _invoke_exception_handler(self, request: Request, exc: Exception) -> Response:
        handler: Callable[[Request, Exception], Any] | None = None
        for cls in type(exc).__mro__:
            if cls in self.exception_handlers:
                handler = self.exception_handlers[cls]
                break
        if handler is None:
            raise exc
        result = handler(request, exc)
        if inspect.isawaitable(result):
            result = await result
        return result

    async def _dispatch_route(self, request: Request) -> Response:
        path = request.url.path
        method_mismatch = False
        for route in self.routes:
            if isinstance(route, Route):
                matched, params = route.matches(path)
                if matched:
                    if request.method not in route.methods:
                        method_mismatch = True
                        continue
                    request.path_params = params
                    result = route.endpoint(request)
                    if inspect.isawaitable(result):
                        result = await result
                    if request.method == "HEAD" and isinstance(result, Response):
                        result.body = b""
                    return result
            elif isinstance(route, Mount):
                matched, params = route.matches(path)
                if matched and isinstance(route.app, StaticFiles):
                    return await route.app.handle(request, params.get("subpath", "/"))
        if method_mismatch:
            return JSONResponse(
                {"error": {"code": "method_not_allowed", "message": "Method not allowed."}},
                status_code=405,
            )
        return JSONResponse(
            {"error": {"code": "not_found", "message": "Route not found."}},
            status_code=404,
        )

    async def handle_request(self, request: Request) -> Response:
        async def terminal(req: Request) -> Response:
            try:
                return await self._dispatch_route(req)
            except Exception as exc:
                return await self._invoke_exception_handler(req, exc)

        handler: Callable[[Request], Awaitable[Response]] = terminal
        for spec in reversed(self.middleware_specs):
            mw = spec.cls(self, **spec.options)
            next_fn = handler

            async def wrapped(req: Request, _mw: BaseHTTPMiddleware = mw, _next: Callable[[Request], Awaitable[Response]] = next_fn) -> Response:
                return await _mw.dispatch(req, _next)

            handler = wrapped

        try:
            return await handler(request)
        except Exception as exc:
            return await self._invoke_exception_handler(request, exc)

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope.get("type") != "http":
            raise NotImplementedError("Only HTTP scope is supported")
        scoped = dict(scope)
        scoped["app"] = self
        request = Request(scoped, receive)
        response = await self.handle_request(request)
        await response(scoped, receive, send)


class ClientResponse:
    def __init__(self, response: Response) -> None:
        self.status_code = response.status_code
        self.headers = response.headers
        self.content = response.body
        self.text = response.body.decode("utf-8", errors="replace")
        self.cookies: dict[str, str] = {}
        for header_val in response.headers.getlist("set-cookie"):
            first = header_val.split(";", 1)[0]
            if "=" in first:
                k, v = first.split("=", 1)
                self.cookies[k.strip()] = v.strip()

    def json(self) -> Any:
        return json.loads(self.text)


class TestClient:
    """In-process ASGI test client with cookie jar matching httpx/Starlette TestClient."""

    def __init__(self, app: Starlette) -> None:
        self.app = app
        self.cookies: dict[str, str] = {}

    def __enter__(self) -> TestClient:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        services = getattr(self.app.state, "services", None)
        if services is not None and hasattr(services, "close"):
            services.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        headers: Mapping[str, str] | None = None,
        cookies: Mapping[str, str] | None = None,
        json_body: Any = None,
        json: Any = None,
        content: bytes | str | None = None,
        data: bytes | str | None = None,
        include_content_length: bool = True,
    ) -> ClientResponse:
        parsed = urllib.parse.urlsplit(path)
        req_headers = MutableHeaders(headers)

        payload_obj = json if json is not None else json_body
        body_bytes = b""
        if payload_obj is not None:
            body_bytes = globals()["json"].dumps(payload_obj).encode("utf-8")
            if "content-type" not in req_headers:
                req_headers["Content-Type"] = "application/json"
        elif content is not None:
            body_bytes = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        elif data is not None:
            body_bytes = data.encode("utf-8") if isinstance(data, str) else bytes(data)

        if body_bytes and include_content_length and "content-length" not in req_headers:
            req_headers["Content-Length"] = str(len(body_bytes))

        merged_cookies = dict(self.cookies)
        if cookies:
            merged_cookies.update(cookies)
        if merged_cookies and "cookie" not in req_headers:
            req_headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in merged_cookies.items())

        raw_headers = [
            (k.lower().encode("latin-1"), v.encode("latin-1"))
            for k, v in req_headers.raw_items()
        ]
        scope: dict[str, Any] = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": parsed.path or "/",
            "query_string": parsed.query.encode("latin-1"),
            "headers": raw_headers,
            "client": ("127.0.0.1", 50000),
            "server": ("testserver", 80),
        }

        sent = False

        async def receive() -> dict[str, Any]:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body_bytes, "more_body": False}
            return {"type": "http.disconnect"}

        captured: list[dict[str, Any]] = []

        async def send(message: dict[str, Any]) -> None:
            captured.append(message)

        asyncio.run(self.app(scope, receive, send))
        start = next(m for m in captured if m["type"] == "http.response.start")
        body_parts = [m.get("body", b"") for m in captured if m["type"] == "http.response.body"]
        resp_headers = MutableHeaders(
            [(k.decode("latin-1"), v.decode("latin-1")) for k, v in start.get("headers", [])]
        )
        response = Response(
            content=b"".join(body_parts),
            status_code=start["status"],
            headers=resp_headers.raw_items(),
        )
        client_resp = ClientResponse(response)
        for header_val in response.headers.getlist("set-cookie"):
            first = header_val.split(";", 1)[0]
            if "=" in first:
                k, v = first.split("=", 1)
                ck = k.strip()
                cv = v.strip()
                if "Max-Age=0" in header_val or cv == "":
                    self.cookies.pop(ck, None)
                else:
                    self.cookies[ck] = cv
        return client_resp

    def get(self, path: str, **kwargs: Any) -> ClientResponse:
        return self.request("GET", path, **kwargs)

    def head(self, path: str, **kwargs: Any) -> ClientResponse:
        return self.request("HEAD", path, **kwargs)

    def options(self, path: str, **kwargs: Any) -> ClientResponse:
        return self.request("OPTIONS", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> ClientResponse:
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> ClientResponse:
        return self.request("PUT", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> ClientResponse:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> ClientResponse:
        return self.request("DELETE", path, **kwargs)
