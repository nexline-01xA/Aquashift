"""CLI alternative to the API: `python -m app.demo.run`

Runs the canonical North River / Pump P-02 demo against a local SQLite file
(or --db :memory:) and prints a summary, without requiring uvicorn or curl.
"""
from __future__ import annotations

import argparse
import json

from app.demo import service as demo_service
from app.services.container import create_app_context


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the AQUA//SHIFT canonical demo from the CLI.")
    parser.add_argument("--db", default="./data/aquashift_cli_demo.db", help="SQLite path, or ':memory:'")
    parser.add_argument("--reset", action="store_true", help="Wipe existing demo state first")
    parser.add_argument(
        "--fail-at",
        choices=["historian", "evidence"],
        default=None,
        help="Inject a one-time failure into the given agent before running, to demo recovery",
    )
    args = parser.parse_args()

    ctx = create_app_context(args.db)
    demo_service.ensure_seed_data(ctx)

    if args.reset:
        demo_service.reset_demo(ctx)
        demo_service.ensure_seed_data(ctx)

    if args.fail_at:
        demo_service.inject_failure(ctx, args.fail_at)
        print(f"Armed one-time failure for agent={args.fail_at!r}\n")

    result = demo_service.start_demo(ctx)
    print("=== AQUA//SHIFT canonical demo result ===")
    print(json.dumps(result, indent=2))

    if not result["incident_id"]:
        print("No incident was created — signals did not correlate.")
        return

    incident = ctx.incident_repo.get(result["incident_id"])
    print(f"\nIncident {incident.id}")
    print(f"  status:     {incident.status.value}")
    print(f"  severity:   {incident.severity.value if incident.severity else 'n/a'}")
    print(f"  confidence: {incident.confidence}")
    print(f"  evidence:   {len(incident.evidence_ids)} item(s)")

    tasks = ctx.task_repo.list(predicate=lambda t: t.incident_id == incident.id)
    print(f"  tasks:      {len(tasks)}")
    for task in tasks:
        print(f"    - {task.title} (owner={task.owner_ref}, due={task.deadline})")

    approvals = ctx.approval_repo.list(predicate=lambda a: a.incident_id == incident.id)
    print(f"  approvals:  {len(approvals)}")
    for approval in approvals:
        print(f"    - {approval.summary} [{approval.state.value}]")

    handovers = ctx.handover_repo.list(predicate=lambda h: h.incident_id == incident.id)
    if handovers:
        handover = handovers[-1]
        print("\n--- Handover ---")
        print(handover.what_changed)
        print("Unresolved:")
        for item in handover.unresolved:
            print(f"  - {item}")
        print("Must verify next shift:")
        for item in handover.must_verify:
            print(f"  - {item}")

    agent_execs = ctx.agent_execution_repo.list(
        predicate=lambda e: e.incident_id == incident.id or e.incident_id is None
    )
    print(f"\n  agent executions recorded: {len(agent_execs)}")


if __name__ == "__main__":
    main()
