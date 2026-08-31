"""Coordinator Agent — GOOGLE_ADK_GEMINI implementation.

Gemini may propose digital workflow actions ONLY from a fixed allowlist —
create_task, schedule_recheck, notify_shift, recommend_operational_action —
enforced at three separate layers: the Pydantic Literal type on the raw
schema, an explicit Python set-membership check here, and (downstream, for
every provider) the Safety Governor's own Tier classification before
anything executes. Gemini never sees or calls any other tool, and nothing it
proposes executes directly — every proposal still becomes a ProposedAction
that goes through app.security.safety_governor exactly like the
LOCAL_DETERMINISTIC provider's proposals do.
"""
from __future__ import annotations

from app.agents.gemini.schemas import ALLOWED_COORDINATOR_ACTION_TYPES, GeminiCoordinatorRawOutput
from app.agents.types import CoordinatorInput, CoordinatorOutput, CoordinatorProposal
from app.integrations.gemini_adk.adk_runner import GeminiOutputValidationError, run_structured_agent
from app.integrations.gemini_adk.prompts import SAFETY_PREAMBLE, build_prompt
from app.models.enums import ExecutionProvider
from app.config import get_settings

_INSTRUCTION = (
    SAFETY_PREAMBLE
    + f"""

TASK: You are the Coordinator component. Given the incident context below, propose zero or more digital \
workflow actions. You may ONLY use these action_type values: {sorted(ALLOWED_COORDINATOR_ACTION_TYPES)}. \
You have no other tools and no ability to affect anything outside this list. Every proposal you make \
will separately be classified by a deterministic Safety Governor before anything executes, and \
recommend_operational_action always requires human approval regardless of what you say — never claim \
otherwise in your rationale. For create_task, payload MUST include "title" and "description" string \
fields."""
)

_REQUIRED_PAYLOAD_KEYS = {
    "create_task": {"title", "description"},
}


class GeminiCoordinatorAgent:
    name = "coordinator"
    provider = ExecutionProvider.GOOGLE_ADK_GEMINI

    def __init__(self) -> None:
        self.model = get_settings().gemini_model
        self.last_model_metadata: dict = {}

    def run(self, input: CoordinatorInput) -> CoordinatorOutput:
        context_block = (
            f"incident_id={input.incident_id} asset_id={input.asset_id} severity={input.severity.value}"
        )
        prompt = build_prompt({"INCIDENT CONTEXT": context_block})

        raw, meta = run_structured_agent(
            agent_name="coordinator",
            instruction=_INSTRUCTION,
            user_content=prompt,
            output_schema=GeminiCoordinatorRawOutput,
        )
        self.last_model_metadata = meta

        proposals: list[CoordinatorProposal] = []
        for raw_proposal in raw.proposals:
            # Defense in depth: the Literal type already constrains this at the
            # schema level, but we re-check explicitly rather than trust it.
            if raw_proposal.action_type not in ALLOWED_COORDINATOR_ACTION_TYPES:
                raise GeminiOutputValidationError(
                    f"coordinator: model proposed disallowed action_type {raw_proposal.action_type!r}"
                )
            required_keys = _REQUIRED_PAYLOAD_KEYS.get(raw_proposal.action_type, set())
            missing = required_keys - raw_proposal.payload.keys()
            if missing:
                raise GeminiOutputValidationError(
                    f"coordinator: {raw_proposal.action_type} proposal missing required payload keys: {missing}"
                )
            proposals.append(
                CoordinatorProposal(
                    action_type=raw_proposal.action_type,
                    payload=raw_proposal.payload,
                    rationale=raw_proposal.rationale,
                )
            )

        return CoordinatorOutput(proposals=proposals)
