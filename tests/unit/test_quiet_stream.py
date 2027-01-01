import json
import pytest
from src.agents.llm import read_completion


async def frames(parts):
    for part in parts:
        yield "data: "+json.dumps({"choices":[{"delta":{"content":part,"reasoning":"hidden"}}]})
    yield 'data: {"usage":{"prompt_tokens":18,"completion_tokens":10},"choices":[]}'
    yield "data: [DONE]"


@pytest.mark.asyncio
async def test_partial_messages_are_delivered_before_usage():
    seen=[]
    async def feed():
        async for line in frames(["first ", "second"]):
            if "usage" in line:
                assert seen==["first ","first second"]
            yield line
    result=await read_completion(feed(),seen.append)
    assert result["usage"]["prompt_tokens"]==18
    assert result["choices"][0]["message"]["content"]=="first second"


@pytest.mark.asyncio
async def test_disconnect_cannot_finish_a_turn():
    async def interrupted():
        yield 'data: {"choices":[{"delta":{"content":"partial"}}]}'
    with pytest.raises(RuntimeError):
        await read_completion(interrupted(),lambda _:None)
