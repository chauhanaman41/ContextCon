from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.routing import Route
from contextlib import asynccontextmanager

from src import quiet_mcp as qm


def test_remote_mcp(monkeypatch):
    class Verifier:
        def verify(self, token, *, resource):
            assert resource == qm.RESOURCE
            if token != "test-session":
                raise qm.AuthError("denied")

    remote = qm.RemoteMCP(Verifier(), ["http://localhost:3000"])

    @asynccontextmanager
    async def lifespan(app):
        async with remote.manager.run():
            yield

    app = FastAPI(lifespan=lifespan)
    app.router.routes.append(Route("/mcp", remote, methods=["POST"]))
    monkeypatch.setattr(qm, "request", lambda path: {"workspace": qm.session.get()[1]})
    body = dict(jsonrpc="2.0", id=1, method="tools/list", params={})
    with TestClient(app) as client:
        response = client.post("/mcp")
        assert response.status_code == 401
        challenge = response.headers["www-authenticate"]
        assert qm.DISCOVERY in challenge and 'scope="openid"' in challenge
        assert "offline_access" not in challenge
        headers = {"Authorization": "Bearer invalid", "Accept": "application/json, text/event-stream"}
        assert client.post("/mcp", headers=headers).status_code == 401
        headers["Authorization"] = "Bearer test-session"
        assert client.post("/mcp", headers={**headers, "Origin":"https://other.invalid"}).status_code == 403
        assert len(client.post("/mcp", headers=headers, json=body).json()["result"]["tools"]) == 7
        body.update(method="tools/call", params={"name":"workspace_status", "arguments":{}})
        for ws in ("first", "second"):
            headers["X-Quiet-Workspace"] = ws
            result = client.post("/mcp", headers=headers, json=body).json()["result"]
            assert ws in result["content"][0]["text"]
            assert qm.session.get() is None
