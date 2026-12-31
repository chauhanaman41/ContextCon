"""Live stdio regression against a local isolated check_roles workspace."""
import asyncio
import httpx
import sys
from uuid import uuid4
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from src.config import Settings


async def main():
    env = {"QUIET_BEARER_TOKEN":Settings.from_env().qh_operator_token,
           "QUIET_API_URL":"http://127.0.0.1:8000/api/v1"}
    server=StdioServerParameters(command=sys.executable,args=["-m","src.quiet_mcp"],env=env)
    async with stdio_client(server) as (reader,writer):
        async with ClientSession(reader,writer) as session:
            await session.initialize()
            names={t.name for t in (await session.list_tools()).tools}
            assert len(names)==7 and not {"approve","accept","delete"} & names
            print("Discovered",len(names),"tools",flush=True)
            async def call(name,**args):
                r=await session.call_tool(name,args)
                if r.isError:
                    print(r.content[0].text[:150])
                    raise RuntimeError(name)
                return r.structuredContent or __import__("json").loads(r.content[0].text)
            assert (await call("workspace_status"))["amp_reachable"]
            for role,hidden in [("support","owner"),("privacy","ticket"),("sales","consent"),("operations","stage"),("lifecycle","ticket")]:
                data=await call("customer_context",role=role,account="AC101")
                assert hidden not in data["profile"] and all(hidden not in e for e in data["history"])
                print(role,"filtered",flush=True)
            assert len((await call("audience",role="support"))["rows"])==50
            review=await call("campaign_review")
            job=await call("start_campaign_job",action="plan",revision=0,request_id=uuid4().hex)
            for _ in range(12):
                status=await call("job_status",job_id=job["job_id"])
                if status["status"]=="failed":
                    break
                await asyncio.sleep(2)
            assert status["status"]=="failed" and "changed" in status["error"]
            params=dict(role="support",question="Show account history",account="AC101",request_id=uuid4().hex)
            reply=await call("ask_quiet",**params)
            assert (await call("ask_quiet",**params))==reply
            async with httpx.AsyncClient(timeout=40,headers={"Authorization":"Bearer "+env["QUIET_BEARER_TOKEN"]}) as api:
                turns=(await api.get(env["QUIET_API_URL"]+"/workspace/quiet?role=support")).json()["turns"]
                assert turns[-1]["conversation"]==reply["conversation"] and turns[-1]["answer"]==reply["answer"]
            print("Intent",reply["intent"],flush=True)
            assert reply["intent"]=="history" and "resolved" in reply["answer"] and "consent" not in reply["answer"]


if __name__=="__main__" and sys.argv[1:]==["--confirm-live"]:
    asyncio.run(main())
