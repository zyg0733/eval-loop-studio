from collections.abc import Callable, Iterator
from dataclasses import FrozenInstanceError

import pytest
from pydantic_ai import (
    AgentRunResult,
    IncompleteToolCall,
    ModelAPIError,
    ModelHTTPError,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
    UsageLimits,
    UserPromptPart,
    models,
)
from pydantic_ai.exceptions import ContentFilterError
from pydantic_ai.models.function import AgentInfo, FunctionModel

from eval_loop_studio.agent import (
    GenerationContext,
    GenerationFailure,
    GenerationFailureCode,
    PydanticCandidateGenerator,
    RunDeps,
)
from eval_loop_studio.domain import AttemptOutput, TaskSpec


@pytest.fixture(autouse=True)
def disable_real_model_requests() -> Iterator[None]:
    with models.override_allow_model_requests(allow_model_requests=False):
        yield


def _task() -> TaskSpec:
    return TaskSpec.model_validate(
        {
            "goal": "Return a JSON object with a name",
            "checks": [{"kind": "valid_json"}],
            "max_iterations": 1,
        }
    )


def _generator_raising(
    error: Exception,
) -> tuple[PydanticCandidateGenerator, list[int]]:
    requests: list[int] = []

    def raise_error(
        _messages: list[ModelMessage],
        _agent_info: AgentInfo,
    ) -> ModelResponse:
        requests.append(1)
        raise error

    generator = PydanticCandidateGenerator.from_model(
        FunctionModel(raise_error, model_name="failing-v1")
    )
    return generator, requests


@pytest.mark.anyio
async def test_generator_passes_fresh_typed_deps_without_altering_messages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given
    captured_deps: list[RunDeps] = []
    captured_prompts: list[str] = []

    def respond(messages: list[ModelMessage], agent_info: AgentInfo) -> ModelResponse:
        request = messages[0]
        assert isinstance(request, ModelRequest)
        prompt = request.parts[0]
        assert isinstance(prompt, UserPromptPart)
        assert isinstance(prompt.content, str)
        captured_prompts.append(prompt.content)
        return ModelResponse(
            parts=[ToolCallPart(agent_info.output_tools[0].name, {"candidate": "ok"})]
        )

    generator = PydanticCandidateGenerator.from_model(FunctionModel(respond))
    original_run = generator.agent.run

    async def capture_run(
        user_prompt: str,
        *,
        deps: RunDeps,
        message_history: tuple[()],
        usage_limits: UsageLimits,
    ) -> AgentRunResult[AttemptOutput]:
        captured_deps.append(deps)
        return await original_run(
            user_prompt,
            deps=deps,
            message_history=message_history,
            usage_limits=usage_limits,
        )

    monkeypatch.setattr(generator.agent, "run", capture_run)
    first_context = GenerationContext(task=_task(), feedback="first")
    second_context = GenerationContext(task=_task(), feedback="second")

    # When
    _ = await generator.generate(first_context)
    _ = await generator.generate(second_context)

    # Then
    assert generator.agent.deps_type is RunDeps
    assert captured_deps == [RunDeps(first_context), RunDeps(second_context)]
    assert captured_deps[0] is not captured_deps[1]
    assert captured_deps[0].context is first_context
    assert captured_deps[1].context is second_context
    assert captured_prompts == [
        first_context.model_dump_json(),
        second_context.model_dump_json(),
    ]
    frozen_field = "context"
    with pytest.raises(FrozenInstanceError):
        setattr(captured_deps[0], frozen_field, second_context)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("error_factory", "expected_code", "expected_message"),
    [
        (
            lambda: TimeoutError("private timeout details"),
            GenerationFailureCode.TIMEOUT,
            "Generation timed out",
        ),
        (
            lambda: UsageLimitExceeded("private usage details"),
            GenerationFailureCode.USAGE_LIMIT,
            "Generation exceeded its usage limit",
        ),
        (
            lambda: ContentFilterError("private filter details"),
            GenerationFailureCode.CONTENT_FILTER,
            "Generation was blocked by the content filter",
        ),
        (
            lambda: IncompleteToolCall("private incomplete details"),
            GenerationFailureCode.INVALID_OUTPUT,
            "The model returned invalid structured output",
        ),
        (
            lambda: ModelHTTPError(
                status_code=500,
                model_name="private-model",
                body={"private": "provider body"},
            ),
            GenerationFailureCode.PROVIDER,
            "The model provider request failed",
        ),
        (
            lambda: ModelAPIError("private-model", "private provider details"),
            GenerationFailureCode.PROVIDER,
            "The model provider request failed",
        ),
        (
            lambda: UnexpectedModelBehavior("private invalid details"),
            GenerationFailureCode.INVALID_OUTPUT,
            "The model returned invalid structured output",
        ),
        (
            lambda: RuntimeError("private internal details"),
            GenerationFailureCode.INTERNAL,
            "Generation failed due to an internal error",
        ),
    ],
)
async def test_each_failure_is_sanitized_without_retry(
    error_factory: Callable[[], Exception],
    expected_code: GenerationFailureCode,
    expected_message: str,
) -> None:
    # Given
    generator, requests = _generator_raising(error_factory())

    # When
    result = await generator.generate(GenerationContext(task=_task()))

    # Then
    assert isinstance(result, GenerationFailure)
    assert result.code is expected_code
    assert result.message == expected_message
    assert "private" not in result.message
    assert result.usage is None
    assert len(requests) == 1
