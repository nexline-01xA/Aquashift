"""Procedure Agent — GOOGLE_ADK_GEMINI implementation.

Retrieval is 100% deterministic keyword matching over the seeded SOP
documents — the exact same data source LOCAL_DETERMINISTIC's ProcedureAgent
uses, just returning the top-N candidates instead of only the single best
match. Gemini selects among those candidates and explains why; it can never
return a document/section/page that wasn't in the retrieved set, and if
nothing was retrieved, Gemini is never even called — "No approved procedure
found." is returned directly by application code.
"""
from __future__ import annotations

from app.agents.gemini.schemas import GeminiProcedureRawOutput
from app.agents.procedure import NO_PROCEDURE_FOUND
from app.agents.types import ProcedureInput, ProcedureMatch, ProcedureOutput
from app.integrations.gemini_adk.adk_runner import GeminiOutputValidationError, run_structured_agent
from app.integrations.gemini_adk.prompts import SAFETY_PREAMBLE, build_prompt
from app.models.enums import ExecutionProvider
from app.models.schemas import Document, DocumentChunk
from app.repositories.sqlite_repository import SqliteRepository
from app.config import get_settings

_TOP_N_CANDIDATES = 5

_INSTRUCTION = (
    SAFETY_PREAMBLE
    + """

TASK: You are the Procedure component. A deterministic keyword search has ALREADY retrieved the candidate \
SOP excerpts below — you cannot see or recall any procedure beyond what's listed. Select the ONE excerpt \
(by its exact chunk_id) that is most relevant to the current investigation and briefly explain why. If \
none of the candidates genuinely apply, set selected_chunk_id to null and explain why in "explanation" — \
do not force a selection, and never describe a procedure that isn't literally one of the candidates below."""
)


def _deterministic_candidates(
    document_repo: SqliteRepository, asset_type: str, keywords: list[str]
) -> list[tuple[int, Document, DocumentChunk]]:
    documents = document_repo.list(predicate=lambda d: d.asset_type in (None, asset_type))
    scored: list[tuple[int, Document, DocumentChunk]] = []
    for doc in documents:
        for chunk in doc.chunks:
            text_lower = chunk.text.lower()
            score = sum(1 for kw in keywords if kw.lower() in text_lower)
            if score > 0:
                scored.append((score, doc, chunk))
    scored.sort(key=lambda item: -item[0])
    return scored[:_TOP_N_CANDIDATES]


class GeminiProcedureAgent:
    name = "procedure"
    provider = ExecutionProvider.GOOGLE_ADK_GEMINI

    def __init__(self, document_repo: SqliteRepository) -> None:
        self.document_repo = document_repo
        self.model = get_settings().gemini_model
        self.last_model_metadata: dict = {}

    def run(self, input: ProcedureInput) -> ProcedureOutput:
        candidates = _deterministic_candidates(self.document_repo, input.asset_type, input.keywords)
        if not candidates:
            return ProcedureOutput(found=False, match=None, message=NO_PROCEDURE_FOUND)

        by_chunk_id = {chunk.id: (doc, chunk) for _score, doc, chunk in candidates}
        block = "\n".join(
            f"- chunk_id={chunk.id} document={doc.title!r} revision={doc.revision} "
            f"section={chunk.section} page={chunk.page} text={chunk.text!r}"
            for _score, doc, chunk in candidates
        )
        prompt = build_prompt({"CANDIDATE SOP EXCERPTS (already retrieved deterministically)": block})

        raw, meta = run_structured_agent(
            agent_name="procedure",
            instruction=_INSTRUCTION,
            user_content=prompt,
            output_schema=GeminiProcedureRawOutput,
        )
        self.last_model_metadata = meta

        if raw.selected_chunk_id is None:
            return ProcedureOutput(found=False, match=None, message=NO_PROCEDURE_FOUND)

        if raw.selected_chunk_id not in by_chunk_id:
            raise GeminiOutputValidationError(
                f"procedure: model selected chunk_id {raw.selected_chunk_id!r} not among retrieved candidates"
            )

        doc, chunk = by_chunk_id[raw.selected_chunk_id]
        match = ProcedureMatch(
            document_id=doc.id,
            title=doc.title,
            revision=doc.revision,
            section=chunk.section,
            page=chunk.page,
            excerpt=chunk.text[:300],
        )
        return ProcedureOutput(
            found=True,
            match=match,
            message=f"Matched {doc.title} §{chunk.section} (rev {doc.revision}) — {raw.explanation}",
        )
