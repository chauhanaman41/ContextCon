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


@pytest.mark.asyncio
async def test_campaign_choices_are_constrained_on_repair():
    from src.agents.llm import StatelessModelClient
    requests=[]
    async def post(url,headers,json):
        requests.append(json)
        text='{"choice":"other"}' if len(requests)==1 else '{"choice":"adoption"}'
        return {"choices":[{"message":{"content":text}}]}
    def validate(value):
        if value["choice"]!="adoption":
            raise ValueError("Invalid choice")
        return value["choice"]
    client=StatelessModelClient(base_url="https://example.invalid",api_key="test",model_id="test",http_post_fn=post)
    result=await client.generate_validated_json(system_prompt="Choose",user_prompt="option",
        choices_allowed=["adoption"],validator=validate)
    assert result.valid and result.repair_attempted
    for request in requests:
        schema=request["response_format"]["json_schema"]["schema"]
        assert schema["properties"]["choice"]["enum"]==["adoption"]


@pytest.mark.asyncio
async def test_quiet_verifies_turn_before_upload():
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock, Mock
    from src.services.workspace import Team
    team=object.__new__(Team)
    team.owner=AsyncMock()
    team.owner.conversation_create.return_value="turn"
    team.owner.set_conversation_id=Mock()
    team.scope="quiet-test"
    team.service=AsyncMock()
    team.service.verify.side_effect=RuntimeError("Stale deployment")
    reader=Mock()
    @asynccontextmanager
    async def session():
        yield
    reader.reuse_session=session
    team.reader=Mock(return_value=reader)
    await team.start(quiet=True)
    with pytest.raises(ExceptionGroup) as failure:
        await team.exchange("analytics","quiet",{})
    assert str(failure.value.exceptions[0])=="Stale deployment"
    team.service.verify.assert_awaited_once_with(conversation_id="turn")
    team.owner.artifact_put_json.assert_not_awaited()
