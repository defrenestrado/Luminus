import json


class Response:
    def __init__(
        self,
        content=b"",
        status_code=200,
        headers=None,
        media_type=None,
        background=None,
    ):
        if isinstance(content, str):
            content = content.encode("utf-8")
        elif content is None:
            content = b""
        self.body = bytes(content)
        self.status_code = int(status_code)
        self.headers = dict(headers or {})
        self.media_type = media_type
        if media_type and "content-type" not in {k.lower() for k in self.headers}:
            self.headers["content-type"] = media_type
        self.background = background


class JSONResponse(Response):
    def __init__(self, content=None, status_code=200, headers=None, media_type=None):
        body = json.dumps(
            content, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        super().__init__(
            body,
            status_code=status_code,
            headers=headers,
            media_type=media_type or "application/json",
        )


class HTMLResponse(Response):
    def __init__(self, content="", status_code=200, headers=None, media_type=None):
        super().__init__(
            content,
            status_code=status_code,
            headers=headers,
            media_type=media_type or "text/html; charset=utf-8",
        )


class PlainTextResponse(Response):
    def __init__(self, content="", status_code=200, headers=None, media_type=None):
        super().__init__(
            content,
            status_code=status_code,
            headers=headers,
            media_type=media_type or "text/plain; charset=utf-8",
        )


class StreamingResponse(Response):
    def __init__(
        self,
        content,
        status_code=200,
        headers=None,
        media_type=None,
        background=None,
    ):
        self.body_iterator = content
        self.status_code = int(status_code)
        self.headers = dict(headers or {})
        self.media_type = media_type
        if media_type and "content-type" not in {k.lower() for k in self.headers}:
            self.headers["content-type"] = media_type
        self.background = background
