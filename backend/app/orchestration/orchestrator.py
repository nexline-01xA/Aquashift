"""Deterministic orchestration core.

This module is intentionally agent-implementation-agnostic: it takes any
callable that looks like an agent step (raises on failure, returns a result on
success) and wraps it with:

  - a persisted AgentExecution record (status transitions, retry count, latency)
  - bounded retry with backoff
  - idempotent tool execution gated by the Safety Governor

This is the piece that makes Section 6 (Failure-Recovery Demo) and Section 9
(Incident Memory / idempotency) real rather than a UI animation.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Callable, TypeVar

from app.models.enums import ActionTier, AgentExecutionStatus, ToolExecutionStatus
from app.models.schemas import AgentExecution, ProposedAction, ToolExecution
from app.repositories.idempotency_store import IdempotencyStore
from app.security.safety_governor import ForbiddenActionError, SafetyGovernor, assert_not_tier_c

T = TypeVar("T")


class MaxRetriesExceeded(Exception):
    pass


class ApprovalRequiredError(Exception):
    """Raised by execute_proposed_action when a Tier B action is submitted
    without force_execute=True. This is not a failure — it's a signal to the
    caller to create an ApprovalRequest instead of running the tool. Callers
    must not catch this and silently proceed; see app/services/incident_workflow.py."""

    def __init__(self, action: ProposedAction, tier: ActionTier) -> None:
        self.action = action
        self.tier = tier
        super().__init__(
            f"action_type={action.action_type!r} is {tier.value}; requires an approved "
            f"ApprovalRequest before execute_proposed_action(force_execute=True) may run it."
        )


@dataclass
class RetryPolicy:
    max_attempts: int = 3
    backoff_seconds: float = 0.0  # 0 in tests/demo; real deployment can raise this


class ExecutionLog:
    """In-memory append-only log the UI/observability layer reads from.
    Firestore-backed persistence swaps in behind the same append()/all() shape."""

    def __init__(self) -> None:
        self.agent_executions: list[AgentExecution] = []
        self.tool_executions: list[ToolExecution] = []

    def append_agent_execution(self, record: AgentExecution) -> None:
        self.agent_executions.append(record)

    def append_tool_execution(self, record: ToolExecution) -> None:
        self.tool_executions.append(record)


class Orchestrator:
    def __init__(
        self,
        idempotency_store: IdempotencyStore,
        safety_governor: SafetyGovernor | None = None,
        retry_policy: RetryPolicy | None = None,
        execution_log: ExecutionLog | None = None,
        on_agent_execution: Callable[[AgentExecution], None] | None = None,
        on_tool_execution: Callable[[ToolExecution], None] | None = None,
    ) -> None:
        self.idempotency_store = idempotency_store
        self.safety_governor = safety_governor or SafetyGovernor()
        self.retry_policy = retry_policy or RetryPolicy()
        self.log = execution_log or ExecutionLog()
        # Optional persistence hooks so a caller (e.g. the FastAPI app wired to
        # SQLite repos) can durably store every execution record as it happens,
        # not just keep it in the in-memory ExecutionLog.
        self._on_agent_execution = on_agent_execution
        self._on_tool_execution = on_tool_execution

    def _emit_agent_execution(self, record: AgentExecution) -> None:
        self.log.append_agent_execution(record)
        if self._on_agent_execution:
            self._on_agent_execution(record)

    def _emit_tool_execution(self, record: ToolExecution) -> None:
        self.log.append_tool_execution(record)
        if self._on_tool_execution:
            self._on_tool_execution(record)

    def run_agent_step(
        self,
        run_id: str,
        incident_id: str | None,
        agent_name: str,
        step: Callable[[], T],
        provider: str | None = None,
        model: str | None = None,
    ) -> T:
        """Executes a single agent step with retry + a persisted execution record
        per attempt. Raises MaxRetriesExceeded if every attempt fails.

        Emits a WORKING record before invoking the step, then a terminal record
        (FAILED or COMPLETED) after, so the timeline reads exactly:
        WORKING -> FAILED -> RECOVERING -> WORKING -> COMPLETED for a
        fail-once-then-succeed run — matching the failure-recovery demo spec.

        provider/model are pure observability metadata (e.g. "GOOGLE_ADK_GEMINI",
        "gemini-2.5-flash") — they never affect control flow.
        """
        last_error: Exception | None = None
        for attempt in range(1, self.retry_policy.max_attempts + 1):
            working_record = AgentExecution(
                run_id=run_id,
                incident_id=incident_id,
                agent_name=agent_name,
                provider=provider,
                model=model,
                status=AgentExecutionStatus.WORKING.value,
                retry_count=attempt - 1,
            )
            self._emit_agent_execution(working_record)
            start = time.monotonic()
            try:
                result = step()
            except Exception as exc:  # noqa: BLE001 - intentionally broad, we classify below
                last_error = exc
                failed_record = working_record.model_copy(
                    update={
                        "id": str(uuid.uuid4()),
                        "status": AgentExecutionStatus.FAILED.value,
                        "error_class": type(exc).__name__,
                        "latency_ms": int((time.monotonic() - start) * 1000),
                    }
                )
                self._emit_agent_execution(failed_record)
                if attempt < self.retry_policy.max_attempts:
                    # Visible "recovering" state before the next attempt.
                    recovering = failed_record.model_copy(
                        update={"id": str(uuid.uuid4()), "status": AgentExecutionStatus.RECOVERING.value}
                    )
                    self._emit_agent_execution(recovering)
                    time.sleep(self.retry_policy.backoff_seconds)
                    continue
                raise MaxRetriesExceeded(
                    f"{agent_name} failed after {self.retry_policy.max_attempts} attempts: {exc}"
                ) from exc
            else:
                completed_record = working_record.model_copy(
                    update={
                        "id": str(uuid.uuid4()),
                        "status": AgentExecutionStatus.COMPLETED.value,
                        "latency_ms": int((time.monotonic() - start) * 1000),
                    }
                )
                self._emit_agent_execution(completed_record)
                return result
        # Unreachable, but keeps type-checkers happy.
        raise MaxRetriesExceeded(str(last_error))

    def execute_proposed_action(
        self,
        action: ProposedAction,
        executor: Callable[[ProposedAction], dict],
        force_execute: bool = False,
    ) -> ToolExecution:
        """Idempotently and safely executes a ProposedAction.

        - Tier C: refuses structurally (assert_not_tier_c raises ForbiddenActionError).
        - Tier A: executes immediately if not already applied for this idempotency key.
        - Tier B: raises ApprovalRequiredError UNLESS force_execute=True, which the
          caller must only pass after a human has approved the corresponding
          ApprovalRequest (see app/services/incident_workflow.py and the
          POST /api/approvals/{id}/approve endpoint). This function has no way
          to know "was this approved" on its own by design — that state lives
          in the ApprovalRequest record, not in a boolean the caller could set
          carelessly from inside agent code.

        Every call here is also the Safety Governor's one and only execution
        point, so this is where its AgentExecution records are emitted — it
        remains deterministic application logic (no model call), but it now
        shows up in the Agent Fleet timeline like every other agent, because
        every proposed action passes through exactly this chokepoint.
        """
        tier = self.safety_governor.classify(action)

        governor_working = AgentExecution(
            run_id=action.incident_id or "no-incident",
            incident_id=action.incident_id,
            agent_name="safety_governor",
            status=AgentExecutionStatus.WORKING.value,
            rationale=f"Classifying proposed action {action.action_type!r}.",
        )
        self._emit_agent_execution(governor_working)

        try:
            assert_not_tier_c(action, self.safety_governor)
        except ForbiddenActionError as exc:
            self._emit_agent_execution(
                governor_working.model_copy(
                    update={
                        "id": str(uuid.uuid4()),
                        "status": AgentExecutionStatus.FAILED.value,
                        "error_class": "ForbiddenActionError",
                        "rationale": f"{action.action_type} classified TIER_C_FORBIDDEN; refused structurally.",
                    }
                )
            )
            raise

        action = action.model_copy(update={"tier": tier})

        if tier is ActionTier.TIER_B_APPROVAL_REQUIRED and not force_execute:
            self._emit_agent_execution(
                governor_working.model_copy(
                    update={
                        "id": str(uuid.uuid4()),
                        "status": AgentExecutionStatus.WAITING.value,
                        "rationale": f"{action.action_type} classified TIER_B_APPROVAL_REQUIRED; "
                        f"held for human approval.",
                    }
                )
            )
            raise ApprovalRequiredError(action, tier)

        if self.idempotency_store.has_seen(action.idempotency_key):
            existing_ref = self.idempotency_store.get_result_ref(action.idempotency_key)
            tool_exec = ToolExecution(
                proposed_action_id=action.id,
                tool_name=action.action_type,
                status=ToolExecutionStatus.SUCCEEDED.value,
                tier=tier,
                result={"deduplicated": True, "existing_ref": existing_ref},
            )
            self._emit_tool_execution(tool_exec)
            self._emit_agent_execution(
                governor_working.model_copy(
                    update={
                        "id": str(uuid.uuid4()),
                        "status": AgentExecutionStatus.COMPLETED.value,
                        "rationale": f"{action.action_type} classified {tier.value}; already applied "
                        f"(idempotent, deduplicated).",
                    }
                )
            )
            return tool_exec

        tool_exec = ToolExecution(
            proposed_action_id=action.id,
            tool_name=action.action_type,
            status=ToolExecutionStatus.PENDING.value,
            tier=tier,
        )
        try:
            result = executor(action)
        except Exception as exc:  # noqa: BLE001
            failed_tool_exec = tool_exec.model_copy(
                update={"status": ToolExecutionStatus.FAILED.value, "error_class": type(exc).__name__}
            )
            self._emit_tool_execution(failed_tool_exec)
            self._emit_agent_execution(
                governor_working.model_copy(
                    update={
                        "id": str(uuid.uuid4()),
                        "status": AgentExecutionStatus.FAILED.value,
                        "error_class": type(exc).__name__,
                        "rationale": f"{action.action_type} classified {tier.value}; execution failed.",
                    }
                )
            )
            raise
        succeeded_tool_exec = tool_exec.model_copy(
            update={"status": ToolExecutionStatus.SUCCEEDED.value, "result": result}
        )
        self.idempotency_store.record(action.idempotency_key, result.get("ref", action.id))
        self._emit_tool_execution(succeeded_tool_exec)
        self._emit_agent_execution(
            governor_working.model_copy(
                update={
                    "id": str(uuid.uuid4()),
                    "status": AgentExecutionStatus.COMPLETED.value,
                    "rationale": f"{action.action_type} classified {tier.value}; executed"
                    + (" autonomously." if tier is ActionTier.TIER_A_AUTONOMOUS else " after human approval."),
                }
            )
        )
        return succeeded_tool_exec
