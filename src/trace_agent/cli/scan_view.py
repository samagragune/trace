"""`trace scan` / `/scan`: composition and terminal rendering for proactive bug finding."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from trace_agent.agent.executor import Approver
from trace_agent.agent.state import AgentTask
from trace_agent.cli.render import render_final_report
from trace_agent.cli.session import RunOptions, build_provider, run_task, scrub_vars
from trace_agent.errors import TraceError
from trace_agent.providers.base import ModelProvider
from trace_agent.safety.permissions import ExecutionMode
from trace_agent.safety.redaction import Redactor
from trace_agent.scan import Evidence, Finding, ScanResult, ScanSummary, run_scan
from trace_agent.storage.config import TraceConfig

BRAND = "#FFF44F"
EVIDENCE_STYLE = {Evidence.PROVEN: "red", Evidence.STRONG: "yellow", Evidence.SUSPECTED: "cyan"}


def render_findings(console: Console, result: ScanResult, chosen: list[Finding]) -> None:
    console.print(f"\n[bold]Scan[/bold] [dim]({result.duration_s:.1f}s)[/dim]")
    for r in result.reports:
        if r.skipped:
            console.print(f"  [dim]- {escape(r.name)}: skipped ({escape(r.skipped)})[/dim]", soft_wrap=True)
        else:
            n = len(r.findings)
            verdict = f"[red]{n} finding{'s' * (n != 1)}[/red]" if n else "[green]clean[/green]"
            console.print(f"  - {escape(r.name)}: {verdict} [dim]{escape(r.ran or '')}[/dim]", soft_wrap=True)
    if not result.findings:
        console.print("\n[green]No problems found.[/green] Tests, checks and logs are clean.")
        return
    table = Table(show_edge=False, header_style="dim", pad_edge=False, box=None, padding=(0, 1))
    for col in ("", "id", "evidence", "sev", "where", "problem"):
        table.add_column(col, overflow="fold")
    chosen_ids = {f.id for f in chosen}
    for f in result.findings:
        table.add_row(
            f"[bold {BRAND}]>[/bold {BRAND}]" if f.id in chosen_ids else " ",
            f.id,
            f"[{EVIDENCE_STYLE[f.evidence]}]{f.evidence.value}[/{EVIDENCE_STYLE[f.evidence]}]",
            f.severity.value,
            escape(f.location or "-"),
            escape(f.title),
        )
    console.print()
    console.print(table)
    if chosen:
        console.print(f"\n[dim]> = fixing now ({len(chosen)}). Proven findings are fixed automatically; "
                      "pick others with --fix-id <id>.[/dim]", soft_wrap=True)
    suspected = [f for f in result.findings if f.evidence is Evidence.SUSPECTED and f.id not in chosen_ids]
    if suspected:
        console.print("[dim]Suspected findings come from a model review and are not proven. To fix one, Trace first "
                      "writes a failing test that reproduces it.[/dim]", soft_wrap=True)


def render_summary(console: Console, summary: ScanSummary) -> None:
    if not summary.fixes:
        return
    console.print("\n[bold]Scan summary[/bold]")
    for o in summary.fixes:
        if o.verified:
            mark = "[green]fixed (verified)[/green]"
        elif o.already_resolved:
            mark = "[green]resolved by an earlier fix[/green]"
        elif o.error:
            mark = f"[red]error[/red] [dim]{escape(o.error)}[/dim]"
        else:
            reason = o.task.stop_reason.value if o.task and o.task.stop_reason else "not fixed"
            mark = f"[yellow]{escape(reason)}[/yellow]"
        undo = f" [dim]undo: trace undo {o.task.id[:8]}[/dim]" if o.task and o.task.changed_files else ""
        console.print(f"  {o.finding.id}  {mark}  {escape(o.finding.title)}{undo}", soft_wrap=True)
    if summary.after is not None:
        console.print(
            f"\n  resolved: [green]{len(summary.resolved)}[/green]   still open: {len(summary.remaining)}   "
            f"needs re-check: {len(summary.recheck)}   "
            f"regressions: {'[red]' + str(len(summary.regressions)) + '[/red]' if summary.regressions else '[green]0[/green]'}"
        )
        for f in summary.remaining:
            console.print(f"  [dim]open[/dim]     {f.id}  {f.evidence.value:<9} {escape(f.title)}", soft_wrap=True)
        for f in summary.recheck:
            console.print(f"  [dim]re-check[/dim] {f.id}  {escape(f.title)} [dim](its code was changed by a fix; "
                          "run trace scan again to re-review)[/dim]", soft_wrap=True)
        for line in summary.regressions:
            console.print(f"  [red]! {escape(line)}[/red] [dim](check the diff; trace undo restores it)[/dim]", soft_wrap=True)


def execute_scan(
    console: Console,
    config: TraceConfig,
    root: Path,
    *,
    approver_factory: Callable[[], Approver],
    mode: ExecutionMode | None = None,
    profile: str | None = None,
    fix: bool = True,
    fix_ids: list[str] | None = None,
    max_fixes: int = 5,
    use_review: bool = True,
    verbose: bool = False,
    provider: ModelProvider | None = None,
) -> ScanSummary:
    root = root.resolve()
    if provider is None and (fix or use_review or fix_ids):
        try:
            provider = build_provider(config, profile=profile)
        except TraceError as exc:
            if fix or fix_ids:
                raise
            console.print(f"[yellow]Model unavailable, skipping the review: {escape(str(exc))}[/yellow]")
    redactor = Redactor()
    if provider is not None and provider.settings.api_key is not None:
        redactor.add_secret(provider.settings.api_key.get_secret_value())

    def fix_one(finding: Finding) -> AgentTask:
        console.print(f"\n[bold {BRAND}]Fixing {finding.id}[/bold {BRAND}]: {escape(finding.title)}", soft_wrap=True)
        options = RunOptions(
            project_root=root, mode=mode, profile=profile, verbose=verbose,
            test_command=finding.reproduce, protect=frozenset(finding.protect),
        )
        task = run_task(finding.task_description(), config, options, console=console,
                        approver=approver_factory(), provider=provider)
        console.print()
        render_final_report(console, task)
        return task

    summary = run_scan(
        root,
        fix_one if (fix or fix_ids) else None,
        provider=provider,
        use_review=use_review,
        auto_proven=fix,
        ids=fix_ids,
        max_fixes=max_fixes,
        scrub_env=scrub_vars(config),
        timeout=max(config.agent.command_timeout_seconds, 120.0),
        redactor=redactor,
        progress=lambda msg: console.print(f"[dim]  {escape(msg)}...[/dim]"),
        on_findings=lambda result, chosen: render_findings(console, result, chosen),
    )
    render_summary(console, summary)
    return summary
