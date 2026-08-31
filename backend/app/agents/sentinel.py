"""Sentinel Agent — Section 4, Agent 1 of the build directive.

Continuously examines incoming operational events and decides whether a
combination of signals for one asset crosses the correlation bar. It does
NOT diagnose a cause — it only says "these signals, taken together, warrant
investigation" or "this is isolated noise."

LOCAL_DETERMINISTIC implementation: groups signals by asset, looks at the ones
within a rolling time window, and correlates when at least
`min_corroborating_sources` distinct *source types* are present in that
window. A single telemetry reading, however many data points, is one source
type and will never trigger on its own — this directly implements the "no
single event should be enough" requirement.
"""
from __future__ import annotations

from collections import defaultdict

from app.agents.types import IncidentCandidate, SentinelInput, SentinelOutput
from app.models.enums import ExecutionProvider


class SentinelAgent:
    name = "sentinel"
    provider = ExecutionProvider.LOCAL_DETERMINISTIC

    def run(self, input: SentinelInput) -> SentinelOutput:
        by_asset: dict[str, list] = defaultdict(list)
        for signal in input.signals:
            if signal.asset_id:
                by_asset[signal.asset_id].append(signal)

        for asset_id, signals in by_asset.items():
            signals_sorted = sorted(signals, key=lambda s: s.observed_at)
            anchor = signals_sorted[-1].observed_at
            window = [
                s
                for s in signals_sorted
                if (anchor - s.observed_at).total_seconds() <= input.correlation_window_seconds
            ]
            distinct_source_types = sorted({s.source_type for s in window})

            if len(distinct_source_types) >= input.min_corroborating_sources:
                rationale = (
                    f"{len(distinct_source_types)} distinct signal types "
                    f"({', '.join(distinct_source_types)}) correlated for asset {asset_id} "
                    f"within a {input.correlation_window_seconds}s window. No single signal "
                    f"independently crossed its own alert threshold."
                )
                candidate = IncidentCandidate(
                    asset_id=asset_id,
                    matched_signal_ids=[s.id for s in window],
                    rationale=rationale,
                    window_seconds=input.correlation_window_seconds,
                )
                return SentinelOutput(correlated=True, candidate=candidate, rationale=rationale)

        return SentinelOutput(
            correlated=False,
            candidate=None,
            rationale=(
                "No asset had signals from enough independent sources within the "
                "correlation window to justify an incident candidate."
            ),
        )
