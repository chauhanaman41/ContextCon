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


@pytest.mark.asyncio
async def test_interruption_closes_provider_and_is_terminal():
    import asyncio
    from src.services.turn_control import TurnControl, Stopped
    turn=TurnControl()
    started=asyncio.Event()
    closed=asyncio.Event()

    async def provider():
        try:
            started.set()
            await asyncio.Event().wait()
        finally:
            closed.set()

    task=asyncio.create_task(turn.generate(provider))
    await started.wait()
    assert await asyncio.to_thread(turn.stop)=="interrupted"
    with pytest.raises(Stopped):
        await task
    assert turn.closed.is_set() and closed.is_set()
    assert turn.stop()=="interrupted"


@pytest.mark.asyncio
async def test_stop_before_start_and_after_completion():
    from src.services.turn_control import TurnControl, Stopped
    async def generate():
        return "reply"
    turn=TurnControl()
    assert turn.stop()=="prevented"
    with pytest.raises(Stopped):
        await turn.generate(generate)
    other=TurnControl()
    assert await other.generate(generate)=="reply"
    assert other.stop()=="finished"
