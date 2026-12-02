"""Proactive bug finding: ``trace scan`` (Build 007).

* ``findings``  - the Finding model, graded PROVEN / STRONG / SUSPECTED, and ranking.
* ``detectors`` - deterministic detectors: failing tests, static analysers, syntax, logs.
* ``review``    - model code review; its findings are only ever SUSPECTED and are validated
                  against the real code.
* ``scanner``   - detect -> fix (via the normal agent loop) -> re-scan -> compare.
"""

from trace_agent.scan.findings import Evidence, Finding, Severity, Source, rank
from trace_agent.scan.scanner import FixOutcome, ScanResult, ScanSummary, detect, run_scan, select

__all__ = [
    "Evidence",
    "Finding",
    "FixOutcome",
    "ScanResult",
    "ScanSummary",
    "Severity",
    "Source",
    "detect",
    "rank",
    "run_scan",
    "select",
]
