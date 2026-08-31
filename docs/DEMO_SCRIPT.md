# AQUA//SHIFT — Demo Script

All data below is **SYNTHETIC**, generated for this hackathon submission. No real facility, real sensor
values, or real operator identities are used.

## Cast

- **Facility:** North River Municipal Water Facility (fictional)
- **Asset:** Pump P-02
- **Outgoing operator:** synthetic identifier `op-priya-nightshift`
- **Incoming operator:** synthetic identifier `op-daniel-dayshift`

## Timeline

| Time (T) | Source | Event |
|---|---|---|
| T-3d | Maintenance | "Pump P-02 intermittent vibration noted during high-flow period. No shutdown required. Inspect during next maintenance window." |
| T 02:13 | Telemetry | Turbidity trending upward, still below configured alert threshold |
| T 02:17 | Telemetry | Pump P-02 vibration amplitude increases |
| T 02:19 | Operator note | "Flow noise near P-02 sounded different during last inspection." |
| T 02:22 | Lab | Observation relevant but not independently conclusive |

## Expected autonomous sequence

1. Sentinel Agent flags the 02:13–02:22 cluster as correlated (not individually alert-worthy) and opens an
   `IncidentCandidate`.
2. Historian Agent retrieves the T-3d maintenance note and any prior P-02 incidents.
3. Evidence Agent normalizes the four signals, timestamps, and equipment references; flags confidence and
   any contradictions.
4. Procedure Agent retrieves the relevant SOP section for pump vibration + turbidity co-occurrence, with
   document/section provenance.
5. Risk Agent produces a severity band (expected: MEDIUM-HIGH) with an explicit uncertainty statement — no
   false precision.
6. Coordinator Agent proposes: create incident, create investigation task, set follow-up deadline, notify
   incoming shift. Each proposal passes through the Safety Governor.
   - Creating the incident/task/notification = **Tier A**, executes autonomously.
   - Any proposal that reads as "recommend adjusting dosing/operations" = **Tier B**, held for human
     approval in the UI.
7. Handover Agent compiles the shift-change package: what changed, evidence considered, what was ruled
   out, what's unresolved, task ownership/deadlines, SOP references, what the incoming operator must
   verify, and stated confidence.

## Failure-recovery demo

Press **Inject Worker Failure** during Historian or Evidence Agent processing (or start the demo with the
`--fail-at=historian` flag). Expected behavior, visible in the Agent Activity Timeline:

1. Attempt marked `FAILED` with error class.
2. Orchestrator retries with backoff, using the same idempotency key.
3. No duplicate incident or task is created.
4. Workflow resumes from the retry and completes normally.

## Demo controls

- **Start Demo** — begins incremental event emission (not an instant final-state dump).
- **Pause Event Stream** — halts emission; agent state remains inspectable.
- **Inject Worker Failure** — forces the next agent invocation to raise, to prove recovery.
- **Reset Demo** — clears demo-run state (does not touch non-demo data).
