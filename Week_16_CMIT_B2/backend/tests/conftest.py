import asyncio
import json as json_lib
import os

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("SECRET_KEY", "test-secret-key-at-least-32-bytes-long")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_suite.db")

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


async def _run_asgi(asgi_app, scope, receive, send):
    await asgi_app(scope, receive, send)


class _Response:
    def __init__(self, status_code: int, body: bytes):
        self.status_code = status_code
        self._body = body

    @property
    def text(self) -> str:
        return self._body.decode("utf-8", errors="replace")

    def json(self):
        return json_lib.loads(self._body.decode("utf-8"))


class SyncASGITestClient:
    """In-process ASGI test client using a direct coroutine stepper (no sockets/IOCP)."""

    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(
        self,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        json=None,
        params: dict[str, str] | None = None,
        files=None,
        data=None,
    ) -> _Response:
        req = httpx.Request(
            method.upper(),
            f"http://testserver{url}",
            headers=headers,
            json=json,
            params=params,
            files=files,
            data=data,
        )
        body = req.read()
        raw_headers = [
            (k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in req.headers.items()
        ]
        path = req.url.path
        query = (
            req.url.query.decode("ascii")
            if isinstance(req.url.query, bytes)
            else (req.url.query or "")
        )

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": query.encode("ascii"),
            "headers": raw_headers,
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }

        req_sent = False
        status_code = 500
        resp_chunks: list[bytes] = []

        async def receive():
            nonlocal req_sent
            if not req_sent:
                req_sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            elif message["type"] == "http.response.body":
                resp_chunks.append(message.get("body", b""))

        asyncio.run(_run_asgi(self._app, scope, receive, send))

        return _Response(status_code=status_code, body=b"".join(resp_chunks))

    def get(self, url: str, **kwargs) -> _Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> _Response:
        return self.request("POST", url, **kwargs)

    def delete(self, url: str, **kwargs) -> _Response:
        return self.request("DELETE", url, **kwargs)


@pytest.fixture()
def db_session(tmp_path):
    db_file = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    yield SyncASGITestClient(app)
    app.dependency_overrides.clear()
