"""Procedure Agent — Section 4, Agent 4.

Retrieves relevant SOP/manual sections from seeded Document/DocumentChunk
records with full provenance. Never invents an SOP. If nothing matches, it
returns the literal "No approved procedure found." (Section 14 requirement).
"""
from __future__ import annotations

from app.agents.types import ProcedureInput, ProcedureMatch, ProcedureOutput
from app.models.enums import ExecutionProvider
from app.repositories.sqlite_repository import SqliteRepository

NO_PROCEDURE_FOUND = "No approved procedure found."


class ProcedureAgent:
    name = "procedure"
    provider = ExecutionProvider.LOCAL_DETERMINISTIC

    def __init__(self, document_repo: SqliteRepository) -> None:
        self.document_repo = document_repo

    def run(self, input: ProcedureInput) -> ProcedureOutput:
        documents = self.document_repo.list(
            predicate=lambda d: d.asset_type in (None, input.asset_type)
        )

        best_doc = None
        best_chunk = None
        best_score = 0
        for doc in documents:
            for chunk in doc.chunks:
                text_lower = chunk.text.lower()
                score = sum(1 for kw in input.keywords if kw.lower() in text_lower)
                if score > best_score:
                    best_score = score
                    best_doc, best_chunk = doc, chunk

        if best_doc is None or best_chunk is None or best_score == 0:
            return ProcedureOutput(found=False, match=None, message=NO_PROCEDURE_FOUND)

        match = ProcedureMatch(
            document_id=best_doc.id,
            title=best_doc.title,
            revision=best_doc.revision,
            section=best_chunk.section,
            page=best_chunk.page,
            excerpt=best_chunk.text[:300],
        )
        return ProcedureOutput(
            found=True,
            match=match,
            message=f"Matched {best_doc.title} §{best_chunk.section} (rev {best_doc.revision}), "
            f"{best_score} keyword hit(s).",
        )
