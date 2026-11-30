param(
    [Parameter(Mandatory)] [string] $PythonExe,
    [Parameter(Mandatory)] [string] $OutputDir
)

$ErrorActionPreference = 'Stop'
$repository = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../../')).Path
$fence = Join-Path $PSScriptRoot '../ops-eval-01-a/runs'
foreach ($entry in Get-ChildItem Env:) {
    if ($entry.Name -match '^(OPSPILOT_|LANGCHAIN_|LANGSMITH_|OTEL_|OPENAI_|ANTHROPIC_|DEEPSEEK_|HTTP_PROXY$|HTTPS_PROXY$|ALL_PROXY$)') {
        Remove-Item -LiteralPath "Env:$($entry.Name)"
    }
}
$env:PYTHONPATH = "$fence;$repository;$(Join-Path $repository 'tests')"
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:OPSPILOT_AUDIT_DENIED_LOG = "$OutputDir.network-denied.log"
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:OTEL_SDK_DISABLED = 'true'
$env:OPSPILOT_ASSISTANT_PROVIDER_ENABLED = '0'
$env:OPSPILOT_LEGACY_PROVIDER_ENABLED = '0'
$env:OPSPILOT_ASSISTANT_RUNTIME_ENABLED = '0'
$env:OPSPILOT_MODEL_NAME = 'deepseek-flash'
$env:OPSPILOT_MODEL_BASE_URL = 'http://127.0.0.1:9'
$env:OPSPILOT_CONTEXT_STRATEGY = 'HYBRID'
$env:OPSPILOT_CONTEXT_WINDOW_TOKENS = '16384'
$env:OPSPILOT_CONTEXT_INPUT_BUDGET_TOKENS = '12000'
$env:OPSPILOT_CONTEXT_OUTPUT_RESERVE_TOKENS = '512'
$env:OPSPILOT_CONTEXT_SAFETY_MARGIN_TOKENS = '1024'

& $PythonExe (Join-Path $PSScriptRoot 'runner.py') --out $OutputDir
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $PythonExe (Join-Path $PSScriptRoot 'collect.py') $OutputDir
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if (Test-Path -LiteralPath $env:OPSPILOT_AUDIT_DENIED_LOG) {
    throw 'Python network fence recorded a blocked non-loopback operation.'
}
