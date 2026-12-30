"""Verify specialist grants without reading documents or printing identity details."""
import asyncio
import argparse
from src.config import Settings
from src.adapters.meko.client import StreamableHttpMekoTransport
from src.adapters.meko.adapter import OwnerMekoAdapter


async def check(cfg, conversation=None):
    if cfg.validate_cloud_mode():
        raise ValueError("Invalid deployment configuration")
    owner = OwnerMekoAdapter(StreamableHttpMekoTransport(cfg.meko_api_url,cfg.meko_owner_api_key),cfg)
    conversation = conversation or await owner.conversation_create(title="CRM role verification",metadata={})
    gate = asyncio.Semaphore(4)
    async def inspect(name,key):
        if not key or key in (cfg.meko_agents_api_key,cfg.meko_owner_api_key) or list(cfg.agent_keys.values()).count(key)!=1:
            print(name,"missing or reused key")
            return False
        client=StreamableHttpMekoTransport(cfg.meko_api_url,key)
        roles={}
        for pack,dp in cfg.datapack_id_map().items():
            async with gate:
                res=await client.call_tool("datapack_describe",{"datapack_id":dp,"conversation_id":conversation})
            grant=res.data.get("grant")
            if isinstance(grant,dict):
                grant=grant.get("role") or grant.get("access_role")
            roles[pack]=("denied" if res.status_code==403 and res.is_error else
                         grant if grant in ("viewer","contributor","owner","editor") else "unverified")
        print(name,roles,flush=True)
        brand = "denied" if name in {"channel","segmentation","copy","analytics"} else "viewer"
        return roles=={"brand":brand,"ops":"contributor","raw":"denied"}
    return all(await asyncio.gather(*(inspect(n,k) for n,k in cfg.agent_keys.items())))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--confirm-live",action="store_true",required=True)
    parser.add_argument("--conversation")
    args=parser.parse_args()
    raise SystemExit(0 if asyncio.run(check(Settings.from_env(),args.conversation)) else 1)
