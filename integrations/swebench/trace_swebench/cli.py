"""trace-swebench: run Trace on SWE-bench Lite and hand its patches to the official harness.

Commands::

    check      what is missing for prediction and for the official evaluation
    predict    Trace on SWE-bench instances -> predictions.jsonl (official format)
    evaluate   the official harness on predictions.jsonl (unmodified run_evaluation)
    gold       the official harness on the dataset's gold patches (validates the setup)
    summary    read the harness's own summary, labelled "SWE-bench Lite sample (n=...)"
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from trace_swebench.dataset import DEFAULT_DATASET, DEFAULT_SPLIT, load_instances
from trace_swebench.harness import (
    check_harness, harness_argv, instance_ids_in, max_workers_limit, model_names_in, summarize,
)
from trace_swebench.patch import DEFAULT_PATH_EXCLUDES
from trace_swebench.runner import TRACE_KEY_ENV, PredictConfig, default_model_name, predict, take_key
from trace_swebench.util import in_container

HOST_WARNING = (
    "Trace runs in auto mode and executes commands from third-party repositories (their tests, setup "
    "scripts, the agent's reproduction scripts). Outside a container or VM those commands run with your "
    "user's access to this machine."
)


def _check_trace(python: str) -> str | None:
    proc = subprocess.run([python, "-m", "trace_agent", "--version"], capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else None


def cmd_check(args: argparse.Namespace) -> int:
    version = _check_trace(args.trace_python)
    print(f"Trace:      {version or 'NOT importable with ' + args.trace_python}")
    print(f"git:        {'ok' if subprocess.run(['git', '--version'], capture_output=True).returncode == 0 else 'MISSING'}")
    print(f"container:  {'yes' if in_container() else 'no (predict needs --allow-host-execution)'}")
    problems = check_harness()
    print("harness:    " + ("ready" if not problems else "not ready"))
    for p in problems:
        print(f"  - {p}")
    print(f"max_workers limit for this machine: {max_workers_limit()}")
    return 0 if version and not problems else 1


def cmd_predict(args: argparse.Namespace) -> int:
    # First thing: move the key out of the environment, before anything (the Trace import check,
    # dataset loading and its helper processes, git) is started and could inherit it.
    key_env = args.key_env or TRACE_KEY_ENV.get(args.provider, "")
    api_key = take_key(key_env)
    if not in_container() and not args.allow_host_execution:
        print(f"Refusing to run: {HOST_WARNING}\nRun inside a container/VM, or pass --allow-host-execution "
              "to accept this.", file=sys.stderr)
        return 2
    if not in_container():
        print(f"warning: {HOST_WARNING}", file=sys.stderr)
    if not _check_trace(args.trace_python):
        print(f"Trace is not importable with {args.trace_python} (pip install the Trace repository first)",
              file=sys.stderr)
        return 2
    instances = load_instances(args.dataset, args.split, instance_ids=args.instance_ids or None, limit=args.limit)
    if not instances:
        print("no instances selected", file=sys.stderr)
        return 2
    excludes = () if args.no_default_excludes else DEFAULT_PATH_EXCLUDES
    cfg = PredictConfig(
        provider=args.provider, model=args.model, model_name=args.model_name or default_model_name(args.model),
        key_env=key_env, api_key=api_key, workdir=args.workdir.resolve(),
        cache=(args.cache or args.workdir / "_repos").resolve(), trace_python=args.trace_python,
        use_broker=not args.no_broker, max_iterations=args.max_iterations, trace_timeout=args.timeout,
        keep_workspaces=args.keep_workspaces, path_excludes=excludes + tuple(args.exclude or ()),
    )
    if not cfg.key_env:
        print(f"no known key variable for provider {args.provider!r}; pass --key-env", file=sys.stderr)
        return 2
    print(f"{len(instances)} instances from {args.dataset} ({args.split}); model_name_or_path={cfg.model_name}")
    predict(instances, cfg, args.output.resolve())
    print(f"\npredictions: {args.output}\nnext: trace-swebench evaluate --predictions {args.output} --run-id <id>")
    return 0


def _run_harness(argv: list[str], dry_run: bool) -> int:
    print("$ " + " ".join(argv))
    if dry_run:
        return 0
    problems = check_harness()
    if problems:
        print("The official harness cannot run here:\n" + "\n".join(f"  - {p}" for p in problems), file=sys.stderr)
        return 2
    return subprocess.call(argv)  # output streams straight to the terminal


def cmd_evaluate(args: argparse.Namespace) -> int:
    predictions = args.predictions.resolve()
    ids = instance_ids_in(predictions)
    if len(model_names_in(predictions)) != 1:
        print("predictions must use a single model_name_or_path", file=sys.stderr)
        return 2
    workers = min(args.max_workers or max_workers_limit(), max_workers_limit())
    argv = harness_argv(predictions=str(predictions), run_id=args.run_id, max_workers=workers, dataset=args.dataset,
                        split=args.split, instance_ids=ids)
    return _run_harness(argv, args.dry_run)


def cmd_gold(args: argparse.Namespace) -> int:
    workers = min(args.max_workers or max_workers_limit(), max_workers_limit())
    argv = harness_argv(predictions="gold", run_id=args.run_id, max_workers=workers, dataset=args.dataset,
                        split=args.split, instance_ids=args.instance_ids or None)
    return _run_harness(argv, args.dry_run)


def cmd_summary(args: argparse.Namespace) -> int:
    predictions = args.predictions.resolve()
    names = model_names_in(predictions)
    if len(names) != 1:
        print("predictions must use a single model_name_or_path", file=sys.stderr)
        return 2
    result = summarize(Path.cwd(), names.pop(), args.run_id, dataset=args.dataset, split=args.split,
                       meta=predictions.with_suffix(".meta.jsonl"))
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    rate = f"{result['resolved_rate']:.1%}" if result["resolved_rate"] is not None else "n/a"
    print(f"{result['label']}: {result['resolved']}/{result['submitted']} resolved ({rate}) - official harness")
    print(f"  completed {result['completed']}, empty patches {result['empty_patches']}, errors {result['errors']}")
    if "trace" in result:
        t = result["trace"]
        print(f"  Trace: {t['total_tokens']:,} tokens, mean {t['mean_seconds']}s/instance, stop reasons {t['stop_reasons']}")
    print(f"  harness summary: {result['harness_summary']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="trace-swebench", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def dataset_opts(p: argparse.ArgumentParser) -> None:
        p.add_argument("--dataset", default=DEFAULT_DATASET, help="HF dataset name or local .json/.jsonl export")
        p.add_argument("--split", default=DEFAULT_SPLIT, help="test (300) or dev (23)")

    p = sub.add_parser("check", help="what is missing for prediction and evaluation")
    p.add_argument("--trace-python", default=sys.executable)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("predict", help="run Trace and write predictions.jsonl")
    dataset_opts(p)
    p.add_argument("--instance-ids", nargs="*", help="only these instances")
    p.add_argument("--limit", type=int, help="first N selected instances")
    p.add_argument("--output", type=Path, default=Path("predictions.jsonl"))
    p.add_argument("--workdir", type=Path, default=Path("swebench_runs"), help="workspaces and logs")
    p.add_argument("--cache", type=Path, help="repository mirror cache (default: <workdir>/_repos)")
    p.add_argument("--provider", default="gemini", choices=sorted(TRACE_KEY_ENV))
    p.add_argument("--model", required=True, help="model id for the provider, e.g. gemini-2.5-pro")
    p.add_argument("--model-name", help="model_name_or_path in predictions (default: trace__<model>)")
    p.add_argument("--key-env", help="environment variable holding the provider key (default: the provider's)")
    p.add_argument("--no-broker", action="store_true",
                   help="give Trace the key directly instead of through the local credential broker")
    p.add_argument("--max-iterations", type=int, default=50)
    p.add_argument("--timeout", type=float, default=1800.0, help="seconds per instance")
    p.add_argument("--trace-python", default=sys.executable, help="interpreter with Trace installed")
    p.add_argument("--exclude", action="append", help="extra git glob pathspec to drop from patches")
    p.add_argument("--no-default-excludes", action="store_true", help="keep root-level reproduce*/repro_* scripts")
    p.add_argument("--keep-workspaces", action="store_true")
    p.add_argument("--allow-host-execution", action="store_true", help="run outside a container (see warning)")
    p.set_defaults(func=cmd_predict)

    for name, func, help_ in (("evaluate", cmd_evaluate, "official harness on predictions"),
                              ("gold", cmd_gold, "official harness on gold patches (setup check)")):
        p = sub.add_parser(name, help=help_)
        dataset_opts(p)
        if name == "evaluate":
            p.add_argument("--predictions", type=Path, required=True)
        else:
            p.add_argument("--instance-ids", nargs="*")
        p.add_argument("--run-id", required=True)
        p.add_argument("--max-workers", type=int)
        p.add_argument("--dry-run", action="store_true", help="print the harness command only")
        p.set_defaults(func=func)

    p = sub.add_parser("summary", help="read the harness summary for a run")
    dataset_opts(p)
    p.add_argument("--predictions", type=Path, required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_summary)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
