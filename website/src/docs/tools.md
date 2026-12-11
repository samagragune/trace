## The contract

Every tool declares a name, a description, a **permission level** and a strict input schema. The JSON schema the model sees is generated from the input model.

```python
class ReadFileInput(ToolInput):          # extra="forbid": unknown arguments are rejected
    path: str
    start_line: int | None = None

class ReadFile(Tool):
    name = "read_file"
    description = "Read a source file."
    permission = PermissionLevel.READ     # required; drives the safety policy
    input_model = ReadFileInput

    def run(self, args: ReadFileInput, ctx: ToolContext) -> ToolResult:
        path = resolve_in_project(ctx.project_root, args.path)   # mandatory for paths
        ...
        return ToolResult.success(text, lines=n)
```

Rules enforced in code:

- The registry rejects tools with an invalid name, no permission level, or a bad input model.
- Model arguments are validated. Malformed JSON, missing fields, wrong types and unknown fields become an error message sent back to the model.
- A successful result can't carry an error; every other result must explain one.
- Output is truncated keeping the head **and** the tail, because test runners print their summary last.
- Tools never decide whether they may run. The safety policy does, before `run` is called.

## Reading and investigating

| Tool | What it does |
|---|---|
| `list_files` | lists files, skipping `.git`, virtualenvs, `node_modules`, caches and build directories; at most 500 entries |
| `read_file` | line-numbered output; refuses sensitive files, binaries and files over 1 MB |
| `search_code` | grep-style search with optional regex and context lines; skips sensitive and binary files; at most 200 lines |
| `find_symbol` | where a name is defined (`def`, `class`, `function`, `fn`, `func`...), source before tests |
| `file_outline` | the classes, functions and methods of one file with line numbers (Python via `ast`) |
| `get_project_info` | languages, package managers, frameworks, test framework and command, git status |
| `parse_stack_trace` | Python, JS, Java/Kotlin, Go, Rust and Ruby traces, mapped to project files, with code at the innermost frame |
| `inspect_logs` | finds log files, then shows matching lines with context plus the tail; scans the newest 5 MB |
| `inspect_git` | read-only git: status, diff, log, show, blame; only offered inside a repository |

All tool output is checked for credential patterns and redacted before it reaches the model.

## Changing code

| Tool | Permission | What it does |
|---|---|---|
| `edit_file` | write | exact text replacement that must match once; on a miss it suggests the closest match; keeps CRLF, BOM and the trailing newline; returns a diff |
| `apply_patch` | write (destructive if it deletes a file) | a multi-file unified diff, all or nothing; line numbers are hints, the context must match |
| `create_file` | write | fails if the file already exists |
| `delete_file` | destructive (write for a file Trace created in this task) | backed up first |

Shared rules for the editing tools:

- They are only offered when a checkpoint store exists, so there is no change Trace couldn't undo.
- Never `.git/` internals or sensitive files; the project boundary is enforced.
- Every write is planned, backed up, written atomically and read back to check it.
- A call that is certain to fail (text not found, ambiguous match) goes back to the model without bothering you with an approval prompt.

## Running things

| Tool | Permission | What it does |
|---|---|---|
| `run_command` | decided per command: read, execute, destructive or blocked | runs without a shell, with a timeout and process-tree kill, inside the write guard; reports files it changed |
| `run_tests` | the detected test command is read-level | runs the test command (or one you give), summarises pytest, jest, vitest, mocha, unittest, cargo, go and maven output, and records **verification evidence** |

Commands run with stdin closed, `CI=true`, and Trace's provider key variables removed from the environment. On Windows, `.cmd` shims are resolved.

## Built-ins

Two names are reserved for the orchestrator. They act on task state, not on your machine:

- `record_hypothesis`: propose a hypothesis, or mark one supported or rejected with evidence.
- `finish_task`: end the task with an outcome. See [The agent loop](/docs/agent-loop#ending-a-task).

That is 17 tools in total, including the two built-ins.

## Adding a tool

Subclass `Tool`, declare its permission and input model, and register it. Nothing in the orchestrator changes. A tool can also implement `assess()` to report a per-call permission (that's how `run_command` turns `pytest` into a read and `rm` into a destructive action), a preview for the approval prompt, or a certain failure.
