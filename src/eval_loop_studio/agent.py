"""Bounded typed candidate generation through Pydantic AI."""

from dataclasses import dataclass
from typing import Annotated, Final, Protocol, assert_never

import anyio
from openai import AsyncOpenAI
from pydantic import AfterValidator, Field, StrictStr
from pydantic_ai import (
    Agent,
    AgentRetries,
    IncompleteToolCall,
    ModelAPIError,
    ModelHTTPError,
    ModelMessage,
    ModelResponse,
    RequestUsage,
    ToolCallPart,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
    UsageLimits,
)
from pydantic_ai.capabilities import Capability
from pydantic_ai.exceptions import ContentFilterError
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from eval_loop_studio import capabilities as _capabilities
from eval_loop_studio import generation_failures as _generation_failures
from eval_loop_studio.canonical import normalize_text
from eval_loop_studio.config import AppSettings, StartupConfigurationError
from eval_loop_studio.domain import AttemptOutput, FrozenModel, TaskSpec, TokenUsage
from eval_loop_studio.generation_failures import (
    generation_failure as _generation_failure,
)

GenerationFailure = _generation_failures.GenerationFailure
GenerationFailureCode = _generation_failures.GenerationFailureCode

type FeedbackText = Annotated[
    StrictStr,
    AfterValidator(normalize_text),
    Field(max_length=2_000),
]

REQUEST_LIMIT: Final = 1
TOOL_CALLS_LIMIT: Final = 0
INPUT_TOKENS_LIMIT: Final = 12_000
OUTPUT_TOKENS_LIMIT: Final = 4_096
TOTAL_TOKENS_LIMIT: Final = 16_096
MODEL_MAX_TOKENS: Final = 4_096
MODEL_TIMEOUT_SECONDS: Final = 60.0


class GenerationContext(FrozenModel):
    """Carry only fresh task data and bounded verifier failure facts."""

    task: TaskSpec
    feedback: FeedbackText | None = None


@dataclass(frozen=True, slots=True)
class RunDeps:
    """Provide one immutable generation context to one agent run."""

    context: GenerationContext


@dataclass(frozen=True, slots=True)
class GeneratedCandidate:
    """Return one validated candidate and its request usage."""

    output: AttemptOutput
    usage: TokenUsage


type GenerationResult = GeneratedCandidate | GenerationFailure


class CandidateGenerator(Protocol):
    """Generate one bounded candidate from a fresh context."""

    @property
    def model_version(self) -> str:
        """Return the server-owned model identifier used for receipts."""
        ...

    async def generate(self, context: GenerationContext) -> GenerationResult:
        """Issue exactly one model request for one candidate."""
        ...

    async def aclose(self) -> None:
        """Close any server-owned provider client."""
        ...


def _model_settings() -> ModelSettings:
    return ModelSettings(max_tokens=MODEL_MAX_TOKENS, timeout=MODEL_TIMEOUT_SECONDS)


def _usage_limits() -> UsageLimits:
    return UsageLimits(
        request_limit=REQUEST_LIMIT,
        tool_calls_limit=TOOL_CALLS_LIMIT,
        input_tokens_limit=INPUT_TOKENS_LIMIT,
        output_tokens_limit=OUTPUT_TOKENS_LIMIT,
        total_tokens_limit=TOTAL_TOKENS_LIMIT,
    )


def _demo_response(
    _messages: list[ModelMessage],
    agent_info: AgentInfo,
) -> ModelResponse:
    output_tool = agent_info.output_tools[0]
    return ModelResponse(
        parts=[
            ToolCallPart(
                tool_name=output_tool.name,
                args={"candidate": '{"name":"Ada"}'},
            )
        ],
        usage=RequestUsage(input_tokens=1, output_tokens=1),
    )


@dataclass(frozen=True, slots=True)
class PydanticCandidateGenerator:
    """Run a reusable stateless agent while keeping every invocation isolated."""

    agent: Agent[RunDeps, AttemptOutput]
    _model: Model
    model_version: str
    _client: AsyncOpenAI | None = None

    @classmethod
    def from_model(
        cls,
        model: Model,
        *,
        client: AsyncOpenAI | None = None,
    ) -> "PydanticCandidateGenerator":
        """Construct the exact zero-retry, zero-tool agent contract."""
        agent: Agent[RunDeps, AttemptOutput] = Agent(
            model,
            output_type=AttemptOutput,
            deps_type=RunDeps,
            model_settings=_model_settings(),
            retries=AgentRetries(tools=0, output=0),
            capabilities=[
                Capability[RunDeps](
                    instructions=_capabilities.GENERATION_GUARD_INSTRUCTIONS,
                    id=_capabilities.CAPABILITY_VERSION,
                    defer_loading=False,
                )
            ],
        )
        return cls(
            agent=agent,
            _model=model,
            model_version=model.model_name,
            _client=client,
        )

    @property
    def model(self) -> Model:
        """Return the server-owned model for lifecycle and configuration inspection."""
        return self._model

    async def generate(self, context: GenerationContext) -> GenerationResult:
        """Issue one bounded request without replaying history."""
        try:
            with anyio.fail_after(MODEL_TIMEOUT_SECONDS):
                result = await self.agent.run(
                    context.model_dump_json(),
                    deps=RunDeps(context=context),
                    message_history=(),
                    usage_limits=_usage_limits(),
                )
            usage = result.usage
            if usage.requests != 1:
                return _generation_failure(GenerationFailureCode.INVALID_OUTPUT)
            return GeneratedCandidate(
                output=result.output,
                usage=TokenUsage(
                    request_count=1,
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    total_tokens=usage.total_tokens,
                ),
            )
        except TimeoutError:
            failure_code = GenerationFailureCode.TIMEOUT
        except UsageLimitExceeded:
            failure_code = GenerationFailureCode.USAGE_LIMIT
        except ContentFilterError:
            failure_code = GenerationFailureCode.CONTENT_FILTER
        except IncompleteToolCall:
            failure_code = GenerationFailureCode.INVALID_OUTPUT
        except ModelHTTPError:
            failure_code = GenerationFailureCode.PROVIDER
        except ModelAPIError:
            failure_code = GenerationFailureCode.PROVIDER
        except UnexpectedModelBehavior:
            failure_code = GenerationFailureCode.INVALID_OUTPUT
        except Exception:  # noqa: BLE001  # noqa: BROAD_EXCEPT_OK
            failure_code = GenerationFailureCode.INTERNAL
        return _generation_failure(failure_code)

    async def aclose(self) -> None:
        """Close the OpenAI SDK client when this generator owns one."""
        if self._client is not None:
            await self._client.close()


def build_candidate_generator(settings: AppSettings) -> CandidateGenerator:
    """Select the generator exclusively from validated server settings."""
    match settings.mode:
        case "demo":
            return PydanticCandidateGenerator.from_model(
                FunctionModel(_demo_response, model_name="demo-v1")
            )
        case "openai":
            if settings.openai_api_key is None or settings.openai_model is None:
                raise StartupConfigurationError
            client = AsyncOpenAI(
                api_key=settings.openai_api_key.get_secret_value(),
                max_retries=0,
            )
            provider = OpenAIProvider(openai_client=client)
            model = OpenAIResponsesModel(settings.openai_model, provider=provider)
            return PydanticCandidateGenerator.from_model(model, client=client)
        case unreachable:
            assert_never(unreachable)
