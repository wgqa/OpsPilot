param(
    [Parameter(Mandatory)] [string] $PythonExe,
    [Parameter(Mandatory)] [string] $OutputDir
)

$ErrorActionPreference = 'Stop'
$expectedBase = 'a0321d568033b0dfdcc40e527d743a698e418761'
$repoRoot = git rev-parse --show-toplevel
if ($LASTEXITCODE -ne 0) {
    throw 'Run from the isolated OpsPilot checkout.'
}

git -C $repoRoot diff --quiet $expectedBase -- opspilot frontend/src tests scripts requirements.lock.txt
if ($LASTEXITCODE -ne 0) {
    throw 'Use a checkout matching the audited runtime and tests.'
}

if (Test-Path -LiteralPath $OutputDir) {
    throw 'Specify a new output directory.'
}
$probeDirectory = (New-Item -ItemType Directory -Path $OutputDir).FullName
$env:PYTHONPATH = "$PSScriptRoot;$repoRoot"
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:OPSPILOT_AUDIT_TEST_BASE = Join-Path $probeDirectory 'fixtures'
$env:OPSPILOT_AUDIT_OUTCOME = Join-Path $probeDirectory 'outcomes.jsonl'
$env:OPSPILOT_AUDIT_DENIED_LOG = Join-Path $probeDirectory 'denied-network.log'
$env:R2_AR03_TRACE_PATH = Join-Path $probeDirectory 'trace.jsonl'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:OPSPILOT_ASSISTANT_PROVIDER_ENABLED = '0'
$env:OPSPILOT_LEGACY_PROVIDER_ENABLED = '0'
$env:OPSPILOT_ASSISTANT_RUNTIME_ENABLED = '0'
$env:OPSPILOT_MODEL_BASE_URL = 'http://127.0.0.1:9'
$env:OPSPILOT_CONTEXT_STRATEGY = 'HYBRID'
$env:OPSPILOT_CONTEXT_INPUT_BUDGET_TOKENS = '12000'

foreach ($key in @(
    'OPSPILOT_MODEL_API_KEY', 'OPSPILOT_ASSISTANT_EXPERIMENT_ID', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY',
    'DEEPSEEK_API_KEY', 'LANGSMITH_API_KEY', 'LANGCHAIN_API_KEY', 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY'
)) {
    Remove-Item -LiteralPath "Env:$key" -ErrorAction SilentlyContinue
}

$cases = @(
    'tests/test_r2_ar03_integrated_journey_01.py::test_j1_material_protocol_comparison_and_checklist_without_binding'
    'tests/test_r2_ar03_integrated_journey_01.py::test_j2_same_session_binding_uses_current_same_event_observation[QUEUED]'
    'tests/test_r2_ar03_integrated_journey_01.py::test_j3_cross_tenant_binding_is_denied_then_material_analysis_continues'
    'tests/test_r2_ar06_eval_01_aggregator.py'
)

Push-Location -LiteralPath $repoRoot
try {
    & $PythonExe (Join-Path $PSScriptRoot 'run_probe.py') -p no:cacheprovider -vv -s --tb=short -o faulthandler_timeout=40 --basetemp=$env:OPSPILOT_AUDIT_TEST_BASE @cases *> (Join-Path $probeDirectory 'pytest.log')
    $probeExit = $LASTEXITCODE
    if (Test-Path -LiteralPath $env:OPSPILOT_AUDIT_DENIED_LOG) {
        throw 'A network attempt outside loopback was fenced. Review the preserved logs.'
    }
    exit $probeExit
}
finally {
    Pop-Location
}
