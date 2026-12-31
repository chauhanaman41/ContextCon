// Public desktop client. Tokens remain in memory and never enter the authorization URL.
import { createHash, randomBytes } from "node:crypto";
import { createServer } from "node:http";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";

const resource = "https://quiet-hours-api.onrender.com/mcp";
const issuer = "https://on-sponge-1392.clerk.accounts.dev";
const client_id = "https://quiet-hours-self.vercel.app/mcp-client.json";
const redirect_uri = "http://127.0.0.1:43871/callback";
const random = () => randomBytes(32).toString("base64url");

export async function authorize(open, {now=Date.now}={}) {
  const metadata = await (await fetch(new URL("/.well-known/oauth-protected-resource/mcp",resource))).json();
  if(metadata.resource!==resource || !metadata.authorization_servers?.includes(issuer)) throw Error("Unexpected OAuth resource");
  const discovery=await (await fetch(issuer+"/.well-known/oauth-authorization-server")).json();
  if(discovery.issuer!==issuer || [discovery.authorization_endpoint,discovery.token_endpoint].some(u=>new URL(u).origin!==issuer))
    throw Error("Unexpected authorization server");
  const state=random(), code_verifier=random();
  const url=new URL(discovery.authorization_endpoint);
  url.search=new URLSearchParams({client_id,redirect_uri,response_type:"code",scope:"openid offline_access",
    resource,state,code_challenge_method:"S256",code_challenge:createHash("sha256").update(code_verifier).digest("base64url")});
  const server=createServer();
  server.listen(43871,"127.0.0.1");
  await once(server,"listening");
  let code, timer;
  try {
    const callback=new Promise((resolve,reject)=>{
      timer=setTimeout(()=>reject(Error("OAuth callback timed out")),150000);
      server.on("request",(req,res)=>{
        const target=new URL(req.url,redirect_uri);
        const p=target.searchParams;
        if(req.method!=="GET" || req.headers.host!=="127.0.0.1:43871" || target.origin+target.pathname!==redirect_uri ||
           p.get("state")!==state || (p.has("iss") && p.get("iss")!==issuer)){
          res.writeHead(400);res.end();return;
        }
        res.writeHead(200,{"Cache-Control":"no-store","Content-Type":"text/plain","Referrer-Policy":"no-referrer"});
        if(!p.get("code")){res.end("Authorization declined.");reject(Error("OAuth denied: "+p.get("error")));return;}
        res.end("Quiet Hours authorization received. You can close this tab.");
        resolve(p.get("code"));
      });
    });
    [code]=await Promise.all([callback,open(url.href)]);
  } finally {
    clearTimeout(timer);
    server.close();
    server.closeIdleConnections();
  }
  let tokens, expiry, refreshing;
  async function exchange(grant) {
    const response=await fetch(discovery.token_endpoint,{method:"POST",redirect:"error",
      body:new URLSearchParams({client_id,resource,...grant})});
    const next=await response.json();
    if(!response.ok || !next.access_token || !(next.expires_in>0)) throw Error("Token exchange failed: "+(next.error??response.status));
    tokens={access_token:next.access_token,refresh_token:next.refresh_token||tokens?.refresh_token};
    if(!tokens.refresh_token) throw Error("No refresh grant issued");
    expiry=now()+Number(next.expires_in)*1000;
  }
  await exchange({grant_type:"authorization_code",code,code_verifier,redirect_uri});
  async function refresh(){
    refreshing??=exchange({grant_type:"refresh_token",refresh_token:tokens.refresh_token}).finally(()=>{refreshing=null});
    await refreshing;
  }
  return async (message,workspace)=>{
    if(now()+60000>=expiry) await refresh();
    const send=()=>fetch(resource,{method:"POST",redirect:"error",headers:{
      "Content-Type":"application/json",Accept:"application/json, text/event-stream",
      Authorization:"Bearer "+tokens.access_token,...(workspace?{"X-Quiet-Workspace":workspace}:{})
    },body:JSON.stringify(message)});
    const prior=tokens;
    let res=await send();
    if(res.status===401){
      if(prior===tokens)await refresh();
      res=await send();
    }
    if(!res.ok) throw Error("MCP HTTP "+res.status);
    if(res.status!==202)return res.json();
  };
}

// Optional stdio bridge for hosts without native OAuth. Only JSON-RPC goes to stdout.
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  const rpc=await authorize(url=>console.error("Open in your browser to authorize Quiet Hours:",url));
  for await(const line of createInterface({input:process.stdin})){
    let message;
    try{
      message=JSON.parse(line);
      const response=await rpc(message,process.env.QUIET_WORKSPACE_ID);
      if(response)console.log(JSON.stringify(response));
    }catch{
      if(message?.id!=null)console.log(JSON.stringify({jsonrpc:"2.0",id:message.id,error:{code:-32000,message:"Quiet Hours request failed. Reconnect to authorize."}}));
    }
  }
}
