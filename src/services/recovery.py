"""Independent AMP checkpoints survive rollback of the enclosing campaign transaction."""
from dataclasses import asdict
from contextlib import contextmanager, nullcontext
from src.services.turn_control import Stopped
from psycopg.types.json import Jsonb

from src.adapters.meko.adapter import ToolCallResult
from src.domain.canonical import sha256_canonical


class PendingWrite(RuntimeError):
    pass


def operation_identity(scope, tool, arguments):
    digest = sha256_canonical(arguments)
    return sha256_canonical([scope, tool, digest]), digest


def lost_inference_receipt(usage, model, digest):
    """Use verified provider counts for a completed call whose output was lost."""
    fields = {"input_tokens","output_tokens","repair_attempted"}
    if (not isinstance(usage,dict) or set(usage)!=fields or type(usage["repair_attempted"]) is not bool
            or any(type(usage[k]) is not int or usage[k]<0 for k in ("input_tokens","output_tokens"))
            or not usage["input_tokens"]):
        raise ValueError("Expected verified token counts and repair flag")
    return dict(valid=False,parsed=None,abstained=True,model_id=model,prompt_hash=digest,
                cache_hit=False,redacted_error="lost_response",**usage)


def safe_receipt(name, data):
    if not isinstance(data,dict):
        raise ValueError("Expected a receipt object")
    if name == "conversation_create":
        key = data.get("conversation_id") or data.get("id")
        if not isinstance(key,str) or not key.strip():
            raise ValueError("Missing conversation receipt")
        return {"conversation_id":key}
    if name == "memory_add":
        entries = data.get("results") or data.get("memories") or []
        first = entries[0] if len(entries)==1 and isinstance(entries[0],dict) else {}
        key = data.get("memory_id") or data.get("id") or first.get("id") or first.get("memory_id")
        if not isinstance(key,str) or not key.strip():
            raise ValueError("Missing memory receipt")
        return {"memory_id":key}
    return {k:v for k,v in data.items() if k in ("id","message_id","promoted_ref","usage_id") and isinstance(v,str) and v.strip()}


class Journal:
    def __init__(self, db, transport):
        self.db, self.transport = db, transport
        self.scope = None
        self.meter = None
        self._turn_connection = None

    @contextmanager
    def reuse_writer(self, writer=None):
        # Keep session advisory locks scoped to this turn and release by closing.
        with (nullcontext(writer) if writer is not None else self.db.connection("app_rw")) as conn:
            self._turn_connection = conn
            try:
                yield
            finally:
                self._turn_connection = None

    @contextmanager
    def _checkpoint(self):
        if self._turn_connection is None:
            with self.db.connection("app_rw") as conn:
                yield conn
        else:
            yield self._turn_connection
            self._turn_connection.commit()

    async def list_tools(self):
        return await self.transport.list_tools()

    async def once(self, tool, arguments, action):
        if not self.scope:
            raise RuntimeError("Write outside campaign scope")
        op, digest = operation_identity(self.scope,tool,arguments)
        with self._checkpoint() as conn:
            conn.execute("SELECT pg_advisory_lock(hashtext(%s))",(op,))
            pending = conn.execute("""SELECT op_key FROM qh_control.write_journal
                WHERE run_ref=%s AND receipt IS NULL AND op_key<>%s LIMIT 1""",(self.scope,op)).fetchone()
            if pending:
                raise PendingWrite(pending["op_key"])
            row = conn.execute("SELECT receipt FROM qh_control.write_journal WHERE op_key=%s",(op,)).fetchone()
            if row:
                if row["receipt"] is None:
                    raise PendingWrite(op)
                return row["receipt"]
            conn.execute("""INSERT INTO qh_control.write_journal(op_key,run_ref,tool,request_digest)
                VALUES (%s,%s,%s,%s)""",(op,self.scope,tool,digest))
            conn.commit()
            try:
                result = await action()
            except Exception as exc:
                raise PendingWrite(op) from exc
            conn.execute("""UPDATE qh_control.write_journal SET receipt=%s,acknowledged_at=now()
                            WHERE op_key=%s""",(Jsonb(result),op))
            return result

    async def call_tool(self, name, arguments):
        # Meko deduplicates artifact_put by content hash. All other reads are repeatable.
        if name not in {"conversation_create","conversation_add_message","memory_add",
                        "memory_promote","track_token_usage"}:
            return await self.transport.call_tool(name,arguments)
        async def send():
            result = await self.transport.call_tool(name,arguments)
            if result.is_error:
                raise RuntimeError("Remote acknowledgement missing for "+name)
            return safe_receipt(name,result.data)
        receipt = await self.once(name,dict(arguments),send)
        return ToolCallResult(tool_name=name,data=receipt)

    async def inference(self, agent, prompt_hash, context_hash, model, invoke):
        from src.agents.llm import ModelCallResult
        async def generate():
            try:
                response = asdict(await invoke())
            except Stopped:
                # A cancelled request is terminal. Do not invent a provider usage count.
                response={"cancelled":True,"usage":"unavailable"}
            if self.meter:
                response["meter"]=self.meter
            response["redacted_error"] = None
            return response
        saved = await self.once("inference", [agent,prompt_hash,context_hash,model],generate)
        if saved.get("expired"):
            raise RuntimeError("Expired assistant turn")
        if saved.get("cancelled"):
            raise Stopped()
        return ModelCallResult(**{k:v for k,v in saved.items() if k!="meter"})
