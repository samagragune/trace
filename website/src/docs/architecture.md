## The short version

The **model** reasons and proposes actions. The **orchestrator** runs the loop and owns control, never strategy. Before the first model call, the **context engine** collects a small, evidence-driven briefing: a project overview, parsed stack traces and the failing code. Every tool call the model proposes goes through the **tool executor**: validated against a schema, authorized by the **safety layer** (a policy, plus you when needed), executed, size-bounded and **redacted**. Only then is the real result fed back to the model.

The **task state** records every action through explicit stages, tracks hypotheses, and refuses to call a task "fixed" without a verified change. Everything the orchestrator touches is an interface, so providers, tools, event sinks and storage can change without changing the loop.

## Packages

Trace is one Python package, `trace_agent` (the distribution is `trace-agent`; the import name avoids Python's built-in `trace` module).

| Package | Responsibility |
|---|---|
| `core` | shared vocabulary: messages, tool calls, tool definitions |
| `providers` | the `ModelProvider` interface, the provider registry, the LiteLLM adapter, a scripted test provider |
| `storage` | config, credentials, the SQLite history |
| `safety` | permission policy, project boundary, redaction, checkpoints, git guard, command classification |
| `tools` | the tool contract, registry, process runner, write guard and the built-in tools |
| `context` | project detection, stack-trace parsing, symbol lookup, the opening briefing |
| `agent` | task state, the orchestrator, the executor, observation handling, prompts |
| `scan` | proactive bug finding: findings, detectors, model review, the scanner |
| `observability` | execution events and sinks |
| `cli` | commands, the chat, the terminal UI, and the one place everything is wired together |

## Dependency direction

Arrows mean "imports". The graph is acyclic; `core` imports nothing from Trace, and only `cli` knows about everything.

```text
cli ──► storage ──► agent ──► tools ──► context
  │                  │  │       │          │
  │                  │  └► providers       │
  │                  └► observability      │
  └──► scan          └────────► safety ◄───┘
                                  ▲
                    core ◄── providers, tools
```

Rules this enforces:

- `agent` never imports `storage` or `cli`, so the loop can be tested with no files and no terminal.
- `providers` never imports `storage`. Saved configuration becomes provider settings in exactly one function, which is also the only place a profile meets a secret.
- `scan` never imports `cli`. The CLI hands it a function that runs one ordinary Trace task per fix.
- LiteLLM is imported by exactly one module, the adapter.

## What `trace run` does

```text
cli run ─► session.run_task()                       (the composition root)
  │ load config.toml ─► resolve the profile and key ─► LiteLLM adapter
  │ Redactor (with the live key)
  │ sink = RedactingSink( CompositeSink[ terminal printer, history store ] )
  ▼
Orchestrator(provider, tool registry, sink, approver, prompt, redactor)
```

1. **Receive.** Create the task; emit `TASK_STARTED`.
2. **Observe.** Build the opening context (overview, parsed traces, code at failing frames, files and symbols the report names), redact it, append it to the task message.
3. **Reason.** Ask the model, offering the tools plus two built-ins: `record_hypothesis` and `finish_task`.
4. **Decide.** No tool call: nudge (at most twice). A hypothesis: update task state. `finish_task`: check the claim. Anything else: authorize.
5. **Authorize.** Validate the arguments, assess the call (effective permission, certain failure, preview), apply the mode's policy, escalate for protected files, ask you if needed.
6. **Act.** Edits go through checkpoints; commands go through the write guard and the shell-free process runner.
7. **Observe the result.** Redact, truncate (head and tail), render.
8. **Update** the action's stage and emit events.
9. **Evaluate.** Repeat detection, violation counts, the failed-fix limit, the turn budget.
10. **Repeat or finish.** Save the task to history; print the final report.

## Task state

```text
Task:    PENDING ─► RUNNING ─► COMPLETED | STOPPED | FAILED | CANCELLED
Action:  REQUESTED ─► AUTHORIZED ─► EXECUTED | FAILED
                   └► DENIED
Hypothesis: proposed ⇄ supported ⇄ rejected   (every transition stored)
```

Illegal transitions, such as executing an action that was never authorized, raise an error. The model *requesting* an action, safety *authorizing* it, it *running*, and the fix being *verified* are four separate facts, recorded separately.

## Events and history

Every step emits an event. Events pass through a redacting sink before reaching the terminal or the SQLite history (`~/.trace/history.db`), which is one append-only event log plus a task table. A composite sink isolates failures: a display error can never kill the task it is displaying. That rule came from a real crash, when a Windows console couldn't print an arrow character and took the whole run down.

## Extension points

None of these needs a change to the orchestrator: a new provider type, a new connection library, a new secret store, a new tool, a new event sink, a new system prompt.

## Size

At Build 009 the test suite had 382 tests; most use real files and real subprocesses, and only the model is scripted. The full, build-by-build architecture is in [ARCHITECTURE.md](https://github.com/samagragune/trace/blob/main/docs/ARCHITECTURE.md).
