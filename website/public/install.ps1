# Trace installer for Windows (PowerShell 5.1 or 7).
#
#   irm https://trace-debugger.vercel.app/install.ps1 | iex
#
# Installs Trace from GitHub into its own isolated environment, using the first of:
#   1. uv     (uv tool install)
#   2. pipx   (pipx install)
#   3. a private virtual environment in %USERPROFILE%\.trace\venv, with its Scripts folder added
#      to your user PATH
# Needs Python 3.11 or newer and git. Rerun it to update. Read it first if you like: it is short.
#
# Environment overrides: TRACE_SOURCE (what to install), TRACE_HOME (default %USERPROFILE%\.trace),
# TRACE_NO_MODIFY_PATH=1 (don't touch your user PATH).

# Run in a child scope: `iex` would otherwise change the caller's session settings.
& {
$ErrorActionPreference = 'Stop'

$Source = if ($env:TRACE_SOURCE) { $env:TRACE_SOURCE } else { 'git+https://github.com/samagragune/trace' }
$TraceHome = if ($env:TRACE_HOME) { $env:TRACE_HOME } else { Join-Path $HOME '.trace' }
$VenvDir = Join-Path $TraceHome 'venv'

function Say($Text) { Write-Host 'trace ' -ForegroundColor Yellow -NoNewline; Write-Host $Text }
# No `exit`: under `irm | iex` it would close the user's terminal.
function Fail($Text) { Write-Host "error $Text" -ForegroundColor Red; throw 'Trace was not installed.' }

function Find-Python {
    # Returns the full path of a Python 3.11+ interpreter, or $null.
    $candidates = @(@('py', '-3.13'), @('py', '-3.12'), @('py', '-3.11'), @('python3'), @('python'))
    foreach ($c in $candidates) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $exe = $c[0]
        $pre = @($c | Select-Object -Skip 1)
        try {
            $path = & $exe @pre -c 'import sys; print(sys.executable) if sys.version_info >= (3, 11) else None' 2>$null
            if ($LASTEXITCODE -eq 0 -and $path) { return "$path".Trim() }
        } catch { }
    }
    return $null
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Fail 'git is needed to fetch Trace. Install it (winget install Git.Git), open a new terminal and run this again.'
}

if (Get-Command uv -ErrorAction SilentlyContinue) {
    Say 'installing with uv'
    uv tool install --force --python '>=3.11' "trace-agent @ $Source"
    if ($LASTEXITCODE -ne 0) { Fail 'uv tool install failed (see above).' }
    $Method = 'uv'
} else {
    $py = Find-Python
    if (-not $py) {
        Fail 'Python 3.11 or newer was not found. Install it (winget install Python.Python.3.12) or install uv (https://docs.astral.sh/uv/), then run this again.'
    }
    if (Get-Command pipx -ErrorAction SilentlyContinue) {
        Say 'installing with pipx'
        pipx install --force --python $py $Source
        if ($LASTEXITCODE -ne 0) { Fail 'pipx install failed (see above).' }
        $Method = 'pipx'
    } else {
        Say "installing into $VenvDir"
        & $py -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { Fail 'could not create a virtual environment.' }
        $venvPy = Join-Path $VenvDir 'Scripts\python.exe'
        & $venvPy -m pip install --quiet --upgrade pip
        & $venvPy -m pip install --quiet --upgrade $Source
        if ($LASTEXITCODE -ne 0) { Fail 'pip install failed (see above).' }
        $scripts = Join-Path $VenvDir 'Scripts'
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if (-not $env:TRACE_NO_MODIFY_PATH -and -not (($userPath -split ';') -contains $scripts)) {
            [Environment]::SetEnvironmentVariable('Path', ($(if ($userPath) { "$userPath;" } else { '' }) + $scripts), 'User')
            Say "added $scripts to your user PATH"
        }
        $env:Path = "$env:Path;$scripts"
        $Method = 'venv'
    }
}

Say "installed ($Method)"
if (Get-Command trace -ErrorAction SilentlyContinue) {
    Say "ready ($(trace --version)). Open a project folder and run: trace"
} else {
    Say 'open a new terminal so PATH updates, then run: trace'
}
}
