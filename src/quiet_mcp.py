"""Quiet Hours MCP over stdio and authenticated Streamable HTTP. Credentials come from the host, never tool arguments."""
import asyncio
import os
from contextvars import ContextVar
from functools import wraps

from mcp.server.transport_security import TransportSecuritySettings
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from src.auth.clerk import AuthError
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
import httpx
from mcp.server.fastmcp import FastMCP
from src.domain.workspace import Role

RESOURCE = "https://quiet-hours-api.onrender.com/mcp"
DISCOVERY = RESOURCE.removesuffix("/mcp") + "/.well-known/oauth-protected-resource/mcp"
CHALLENGE = f'Bearer scope="openid offline_access", resource_metadata="{DISCOVERY}"'
session = ContextVar("remote_session", default=None)
mcp = FastMCP("Quiet Hours")


async def _internal(app, principal, method, path, **kwargs):
    # Pass identity in the private ASGI scope. No public header can assert this field.
    async def scoped(scope, receive, send):
        scope["quiet.mcp_user"] = principal
        await app(scope, receive, send)

    transport = httpx.ASGITransport(app=scoped)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
        return await client.request(method, "/api/v1/workspace"+path, **kwargs)


def request(path="", *, role=None, body=None, key=None):
    base=os.environ.get("QUIET_API_URL","http://127.0.0.1:8000/api/v1").rstrip("/")

    url=urlsplit(base)
    if not session.get() and url.scheme!="https" and not (url.scheme=="http" and url.hostname in ("localhost","127.0.0.1")):
        raise ValueError("HTTPS required outside loopback")
    if session.get():
        principal, ws, app, loop = session.get()
        headers = {}
    else:
        ws=os.environ.get("QUIET_WORKSPACE_ID")
        token_path=os.environ.get("QUIET_SESSION_FILE")
        token=Path(token_path).read_text(encoding="utf-8").strip() if token_path else os.environ["QUIET_BEARER_TOKEN"]
        headers={"Authorization":"Bearer "+token}
    params={}
    if ws:
        params["workspace_id"]=ws
    if role:
        params["role"]=role
    if body is not None:
        if not key or len(key)<8:
            raise ValueError("Supply a stable request ID")
        headers["Idempotency-Key"]=key
    method = "GET" if body is None else "POST"
    kwargs = dict(params=params,headers=headers,json=body,timeout=180)
    if session.get():
        task = _internal(app, principal, method, path, **kwargs)
        r = asyncio.run_coroutine_threadsafe(task, loop).result(timeout=180)
    else:
        r = httpx.request(method,base+"/workspace"+path,**kwargs)
    if not r.is_success:
        raise ValueError(f"Workspace returned {r.status_code}. Check permissions, revision and session.")
    return r.json()


@mcp.tool()
def workspace_status():
    """Read readiness, grants and revision for the bound workspace."""
    return request("/status")


@mcp.tool()
def customer_context(role:Role, account:str):
    """Retrieve only authorized fields, interaction timeline and applicable policy."""
    data=request(role=role)
    row=next((r for r in data["rows"] if r["account"]==account),None)
    if not row:
        raise ValueError("Unknown account")
    result={"revision":data["revision"],"profile":row,"history":data["history"].get(account,[])}
    if "policy" in data:
        result["policy"]=data["policy"]
    if "plan" in data:
        result["recommendation"]=data["plan"].get(account)
        result["lessons"]=data["lessons"]
    return result


@mcp.tool()
def audience(role:Role, offset:int=0):
    """Read up to 50 role-scoped accounts for research or segmentation."""
    data=request(role=role)
    if offset<0:
        raise ValueError("Invalid offset")
    return {"revision":data["revision"],"rows":data["rows"][offset:offset+50],"total":len(data["rows"])}


@mcp.tool()
def campaign_review():
    """Read draft brief, learning candidates, approved lessons and decision traces."""
    data=request(role="lifecycle")
    return {k:data[k] for k in ("revision","brief","status","lessons","evidence","trace")}


@mcp.tool()
def ask_quiet(role:Role, question:str, request_id:str, account:str=""):
    """Ask Quiet AI for grounded guidance. Suggestions require separate human confirmation."""
    return request("/quiet",body=dict(role=role,question=question,account=account),key=request_id)


@mcp.tool()
def start_campaign_job(action:Literal["plan","results"], revision:int, request_id:str, csv:str=""):
    """Draft a plan or analyze complete observed results CSV. No approval or delivery."""
    return request("/jobs",body=dict(role="lifecycle",action=action,revision=revision,csv=csv),key=request_id)


@mcp.tool()
def job_status(job_id:str):
    """Check a campaign task and read its results when complete."""
    if not job_id or not job_id.replace("_","").replace("-","").isalnum():
        raise ValueError("Invalid job ID")
    return request("/jobs/"+job_id)


def _threaded(tool):
    @wraps(tool)
    async def invoke(*args, **kwargs):
        if not session.get():
            raise ValueError("Missing remote session")
        # Leave the FastAPI worker pool free to handle the inner REST requests.
        return await asyncio.to_thread(tool, *args, **kwargs)
    return invoke


class RemoteMCP:
    def __init__(self, verifier, origins):
        self.verifier = verifier
        self.origins = origins
        server = FastMCP(
            "Quiet Hours", stateless_http=True, json_response=True,
            transport_security=TransportSecuritySettings(
                enable_dns_rebinding_protection=True,
                allowed_hosts=["quiet-hours-api.onrender.com", "localhost:*", "127.0.0.1:*", "testserver"],
                allowed_origins=origins,
            ),
        )
        for tool in (workspace_status, customer_context, audience, campaign_review,
                     ask_quiet, start_campaign_job, job_status):
            server.add_tool(_threaded(tool))
        server.streamable_http_app()
        self.manager = server.session_manager

    async def __call__(self, scope, receive, send):
        headers = Request(scope).headers
        origin = headers.get("origin")
        scheme, _, token = headers.get("authorization", "").partition(" ")
        if origin is not None and origin not in self.origins:
            response = JSONResponse({"detail": "Origin denied"}, 403)
        elif not self.verifier and token:
            response = JSONResponse({"detail": "Authentication unavailable"}, 503)
        else:
            try:
                if scheme.lower() != "bearer" or not token:
                    raise AuthError("Missing token")
                principal = await run_in_threadpool(self.verifier.verify, token, resource=RESOURCE)
            except AuthError:
                response = JSONResponse({"detail": "Clerk OAuth access token required"}, 401,
                                        headers={"WWW-Authenticate": CHALLENGE})
            else:
                handle = session.set((principal, headers.get("x-quiet-workspace"), scope["app"], asyncio.get_running_loop()))
                try:
                    return await self.manager.handle_request(scope, receive, send)
                finally:
                    session.reset(handle)
        await response(scope, receive, send)


if __name__=="__main__":
    mcp.run(transport="stdio")
