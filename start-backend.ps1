$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
if (Test-Path (Join-Path $Root '.env')) {
    Get-Content (Join-Path $Root '.env') | ForEach-Object {
        if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$' -and $Matches[2] -notmatch '^\s*#') {
            [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2].Trim(), 'Process')
        }
    }
}
if (-not $env:DATABASE_URL) { $env:DATABASE_URL = 'postgresql+psycopg://studio:localdev-change-me@127.0.0.1:5432/studio' }
if (-not $env:DATA_DIR) { $env:DATA_DIR = Join-Path $Root 'data\books' }
if (-not $env:LLM_ARCHIVE_DIR) { $env:LLM_ARCHIVE_DIR = Join-Path $Root 'data\llm-archive' }
if (-not $env:CREDENTIAL_ENCRYPTION_KEY) { throw 'Set CREDENTIAL_ENCRYPTION_KEY in .env (copy .env.example first).' }
$Venv = Join-Path $Root '.venv'
if (-not (Test-Path (Join-Path $Venv 'Scripts\python.exe'))) { python -m venv $Venv }
& (Join-Path $Venv 'Scripts\python.exe') -m pip install -r (Join-Path $Root 'app\requirements.txt')
Push-Location (Join-Path $Root 'app')
try { & (Join-Path $Venv 'Scripts\python.exe') -m uvicorn main:app --reload --host 127.0.0.1 --port 8000 }
finally { Pop-Location }
