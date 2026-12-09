"""SWE-bench instances, reduced to what the agent may see.

Trace receives only ``problem_statement`` and a checkout of ``repo`` at ``base_commit``. The gold
``patch``, ``test_patch``, ``FAIL_TO_PASS``, ``PASS_TO_PASS`` and ``hints_text`` fields are dropped
here, before anything is written to disk or reaches the agent.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DATASET = "SWE-bench/SWE-bench_Lite"
DEFAULT_SPLIT = "test"
SPLIT_SIZES = {("SWE-bench/SWE-bench_Lite", "test"): 300, ("SWE-bench/SWE-bench_Lite", "dev"): 23,
               ("princeton-nlp/SWE-bench_Lite", "test"): 300, ("princeton-nlp/SWE-bench_Lite", "dev"): 23}

AGENT_VISIBLE_FIELDS = ("instance_id", "repo", "base_commit", "problem_statement")
HIDDEN_FIELDS = ("patch", "test_patch", "FAIL_TO_PASS", "PASS_TO_PASS", "hints_text")


@dataclass(frozen=True)
class Instance:
    instance_id: str
    repo: str  # "owner/name"
    base_commit: str
    problem_statement: str


def _visible(row: dict) -> Instance:
    missing = [f for f in AGENT_VISIBLE_FIELDS if not row.get(f)]
    if missing:
        raise ValueError(f"instance {row.get('instance_id', '?')} lacks fields: {', '.join(missing)}")
    return Instance(*(str(row[f]) for f in AGENT_VISIBLE_FIELDS))


def _read_local(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    if text.lstrip().startswith("["):
        return json.loads(text)
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _read_hub(name: str, split: str) -> list[dict]:
    try:
        from datasets import load_dataset  # optional dependency
    except ImportError:
        raise SystemExit(
            "loading a dataset by name needs the 'datasets' package (pip install datasets), "
            "or pass a local .json/.jsonl export with --dataset"
        ) from None
    return [dict(row) for row in load_dataset(name, split=split)]


def load_instances(source: str = DEFAULT_DATASET, split: str = DEFAULT_SPLIT, *,
                   instance_ids: list[str] | None = None, limit: int | None = None) -> list[Instance]:
    """Instances from a local JSON/JSONL export or a Hugging Face dataset name, in dataset order."""
    path = Path(source)
    rows = _read_local(path) if path.suffix in (".json", ".jsonl") and path.is_file() else _read_hub(source, split)
    if instance_ids:
        wanted = set(instance_ids)
        rows = [r for r in rows if r.get("instance_id") in wanted]
        missing = wanted - {r["instance_id"] for r in rows}
        if missing:
            raise SystemExit(f"instances not found in {source} ({split}): {', '.join(sorted(missing))}")
    instances = [_visible(r) for r in rows]
    return instances[:limit] if limit else instances


def sample_label(n: int, dataset: str = DEFAULT_DATASET, split: str = DEFAULT_SPLIT) -> str:
    """How results must be labelled: a subset is a *sample*, never "SWE-bench Lite"."""
    full = SPLIT_SIZES.get((dataset, split))
    name = "SWE-bench Lite" if "lite" in dataset.lower() else dataset.rsplit("/", 1)[-1]
    suffix = "" if split == "test" else f" {split} split"
    if full is not None and n >= full:
        return f"{name}{suffix} (full, n={n})"
    return f"{name}{suffix} sample (n={n})"
