param(
    [Parameter(Mandatory)] [string] $PythonExe,
    [Parameter(Mandatory)] [string] $OutputDir,
    [string] $ExecuteSha,
    [string] $AuthorizationRecord,
    [string] $ReadinessRecord,
    [string] $LocalPrecheck,
    [string] $CredentialConfig,
    [switch] $PrepareLocal,
    [switch] $Mock
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../../')).Path
$fence = Join-Path $PSScriptRoot '../ops-eval-01-a/runs'
foreach ($entry in Get-ChildItem Env:) {
    if ($entry.Name -match '^(OPSPILOT_|LANGCHAIN_|LANGSMITH_|OTEL_|OPENAI_|ANTHROPIC_|DEEPSEEK_|HTTP_PROXY$|HTTPS_PROXY$|ALL_PROXY$)') {
        Remove-Item -LiteralPath "Env:$($entry.Name)"
    }
}
$env:PYTHONPATH = "$fence;$repo;$(Join-Path $repo 'tests')"
$env:OPSPILOT_AUDIT_DENIED_LOG = "$OutputDir.network-denied.log"
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:OTEL_SDK_DISABLED = 'true'
$runArgs = @('--out', $OutputDir)
if ($ExecuteSha) { $runArgs += @('--execute-sha', $ExecuteSha) }
if ($AuthorizationRecord) { $runArgs += @('--authorization-record', $AuthorizationRecord) }
if ($ReadinessRecord) { $runArgs += @('--readiness-record', $ReadinessRecord) }
if ($LocalPrecheck) { $runArgs += @('--local-precheck', $LocalPrecheck) }
if ($CredentialConfig) { $runArgs += @('--credential-config', $CredentialConfig) }
if ($PrepareLocal) { $runArgs += '--prepare-local' }
if ($Mock) { $runArgs += '--mock' }
& $PythonExe (Join-Path $PSScriptRoot 'run_memory.py') @runArgs
exit $LASTEXITCODE
