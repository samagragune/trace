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

function Install-WithProgress($Python, $Spec) {
    # pip has no overall progress bar, so Trace builds one:
    #   0-50%   download: resolve once (--dry-run --report) to learn how many packages are needed,
    #           then count pip's "Collecting" lines as the real run fetches them;
    #   50-100% install: count the packages that have landed in site-packages (pip prints nothing
    #           while it unpacks, which is most of the time on Windows).
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("trace-install-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $tmp | Out-Null
    $report = Join-Path $tmp 'report.json'; $out = Join-Path $tmp 'pip.log'; $err = Join-Path $tmp 'pip.err'
    $site = Join-Path (Split-Path (Split-Path $Python)) 'Lib\site-packages'
    $installed = { @(Get-ChildItem $site -Filter '*.dist-info' -Directory -ErrorAction SilentlyContinue).Count }
    try {
        Write-Progress -Activity 'Installing Trace' -Status 'Resolving dependencies...' -PercentComplete 0
        Say 'resolving dependencies...'
        $p = Start-Process -FilePath $Python -NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError $err `
            -ArgumentList "-m pip install --dry-run --ignore-installed --quiet --disable-pip-version-check --report `"$report`" `"$Spec`""
        $null = $p.Handle; $p.WaitForExit()
        $total = 0
        if ($p.ExitCode -eq 0 -and (Test-Path $report)) { $total = @((Get-Content $report -Raw | ConvertFrom-Json).install).Count }
        if ($total -lt 1) { $total = 70 }  # resolution failed: the real run below will say why
        $before = & $installed
        Say "downloading and installing $total packages"

        $p = Start-Process -FilePath $Python -NoNewWindow -PassThru -RedirectStandardOutput $out -RedirectStandardError $err `
            -ArgumentList "-m pip install --upgrade --progress-bar off --disable-pip-version-check `"$Spec`""
        $null = $p.Handle  # Windows PowerShell 5.1 loses ExitCode unless the handle is opened early
        $lastShown = -1; $started = Get-Date
        while ($true) {
            $exited = $p.WaitForExit(700)
            $log = @(Get-Content $out -ErrorAction SilentlyContinue)
            $collected = @($log | Where-Object { $_ -match '^(Collecting|Requirement already satisfied)' }).Count
            $current = ($log | Where-Object { $_ -match '^(Collecting|\s*Downloading) ' } | Select-Object -Last 1)
            $order = $log | Where-Object { $_ -match '^Installing collected packages: ' } | Select-Object -First 1
            if ($order) {
                # pip installs in the order it lists here; the next one without a dist-info is in progress.
                $names = @(($order -replace '^Installing collected packages: ', '') -split ',\s*')
                $done = [Math]::Min($total, [Math]::Max(0, (& $installed) - $before))
                $pct = 50 + [int](49 * $done / $total)
                $short = "installing: $done of $total packages unpacked"
                $now = if ($done -lt $names.Count) { $names[$done] } else { '' }
                $status = "$short  $now  ($([int]((Get-Date) - $started).TotalSeconds)s)"
                if ($now -eq 'litellm') { $status += '  litellm is large (thousands of files): this step takes a few minutes' }
            } else {
                $pct = [int](50 * [Math]::Min($collected, $total) / $total)
                $short = "downloading: $([Math]::Min($collected, $total)) of $total packages"
                $status = "$short  $("$current".Trim())"
            }
            $elapsed = [int]((Get-Date) - $started).TotalSeconds
            Write-Progress -Activity 'Installing Trace' -Status "$pct%  $status" -PercentComplete $pct
            if ([int]($pct / 10) -gt $lastShown) {
                $lastShown = [int]($pct / 10)
                Write-Host ("      {0,3}%  {1}  ({2}s)" -f $pct, $short, $elapsed) -ForegroundColor DarkGray
            }
            if ($exited) { break }
        }
        $p.WaitForExit()
        $code = $p.ExitCode
        if ($code -eq 0) { Write-Host ("      100%  done  ({0}s)" -f [int]((Get-Date) - $started).TotalSeconds) -ForegroundColor DarkGray }
    } finally {
        Write-Progress -Activity 'Installing Trace' -Completed
    }
    if ($code -ne 0) {
        Get-Content $out, $err -ErrorAction SilentlyContinue | Select-Object -Last 25 | ForEach-Object { Write-Host "  $_" }
        Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
        Fail 'pip install failed (last lines above).'
    }
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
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
        Say "[1/3] creating an environment in $VenvDir"
        & $py -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { Fail 'could not create a virtual environment.' }
        $venvPy = Join-Path $VenvDir 'Scripts\python.exe'
        $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        & $venvPy -m pip install --quiet --upgrade --disable-pip-version-check pip 2>&1 | Out-Null
        $ErrorActionPreference = $eap
        Say '[2/3] installing Trace and its dependencies (about 60 packages; a few minutes on a slow connection)'
        Install-WithProgress $venvPy $Source
        Say '[3/3] putting trace on your PATH'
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
    Say "ready ($(trace --version)). cd into your project folder and run: trace"
    if ($Method -eq 'venv') {
        Say 'other terminals: open a new one. Terminals inside VS Code, Cursor or an already-open Windows Terminal'
        Say 'keep the old PATH until you fully restart that app, or run in them:'
        Write-Host '  $env:Path = [Environment]::GetEnvironmentVariable(''Path'',''Machine'') + '';'' + [Environment]::GetEnvironmentVariable(''Path'',''User'')' -ForegroundColor Gray
    }
} else {
    Say 'open a new terminal so PATH updates, then run: trace'
}
}
