$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw 'Node.js and npm are required to run the frontend locally.' }
Push-Location (Join-Path $Root 'web')
try {
    if (-not (Test-Path 'node_modules')) { npm install }
    npm run dev
}
finally { Pop-Location }
