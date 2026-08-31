"""Risk Agent — GOOGLE_ADK_GEMINI implementation.

The numeric score, severity band, and confidence are computed by the exact
same deterministic app.agents.risk.RiskAgent used by LOCAL_DETERMINISTIC —
that computation is never delegated to Gemini. Gemini is only asked to write
a fuller natural-language explanation of the uncertainty and escalation
rationale; the returned RiskOutput's severity/score/confidence are always the
deterministic ones, unconditionally, regardless of what Gemini says.
"""
from __future__ import annotations

from app.agents.gemini.schemas import GeminiRiskRawOutput
from app.agents.risk import RiskAgent as DeterministicRiskAgent
from app.agents.types import RiskInput, RiskOutput
from app.integrations.gemini_adk.adk_runner import run_structured_agent
from app.integrations.gemini_adk.prompts import SAFETY_PREAMBLE, build_prompt
from app.models.enums import ExecutionProvider
from app.config import get_settings

_INSTRUCTION = (
    SAFETY_PREAMBLE
    + """

TASK: You are the Risk explanation component. A deterministic scoring function has ALREADY computed the \
severity, numeric score, and confidence below — you cannot change them and must not restate different \
numbers. Your only job is to write a short, concrete explanation of (a) what the main sources of \
uncertainty are in this assessment, and (b) in plain terms, what escalating vs. not escalating would mean \
operationally. Do not invent additional risk factors beyond what's listed."""
)


class GeminiRiskAgent:
    name = "risk"
    provider = ExecutionProvider.GOOGLE_ADK_GEMINI

    def __init__(self) -> None:
        self._deterministic = DeterministicRiskAgent()
        self.model = get_settings().gemini_model
        self.last_model_metadata: dict = {}

    def run(self, input: RiskInput) -> RiskOutput:
        # The score/severity/confidence computation itself is 100% deterministic
        # and identical to the LOCAL_DETERMINISTIC provider — see the directive's
        # explicit requirement that Gemini "MUST NOT replace the deterministic
        # score calculation."
        deterministic_result = self._deterministic.run(input)

        block = (
            f"severity={deterministic_result.severity.value} score={deterministic_result.score}/100 "
            f"confidence={deterministic_result.confidence} "
            f"factors={deterministic_result.contributing_factors}"
        )
        prompt = build_prompt({"DETERMINISTIC RISK CALCULATION (fixed — explain it, do not change it)": block})

        raw, meta = run_structured_agent(
            agent_name="risk",
            instruction=_INSTRUCTION,
            user_content=prompt,
            output_schema=GeminiRiskRawOutput,
        )
        self.last_model_metadata = meta

        combined_statement = (
            f"{deterministic_result.uncertainty_statement} {raw.uncertainty_explanation} "
            f"{raw.escalation_rationale}"
        ).strip()

        # severity/score/confidence/contributing_factors are carried through
        # UNCHANGED from the deterministic computation — only the prose
        # explanation is augmented.
        return deterministic_result.model_copy(update={"uncertainty_statement": combined_statement})
