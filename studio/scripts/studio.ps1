# Sandwich Studio for Codex and other agents (see AGENTS.md). Run it from the folder your session was started in:
#   powershell -ExecutionPolicy Bypass -File "<Studio program folder>\scripts\studio.ps1" status
#   ... studio.ps1 list | describe <operation> | run <operation> key=value key=value ...
# Quote each argument as a whole. Text with double quotes is safest in a JSON file: run <operation> --json-file args.json
# It finds the project from the current folder and refuses instead of guessing. It starts no service and stops nothing.
$Product = Split-Path -Parent $PSScriptRoot
$python = Join-Path $Product '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { Write-Host '{"ok": false, "error": "NOT_INSTALLED: run scripts\\install-windows.ps1 in the Studio program folder (a HUMAN decision)"}'; exit 2 }
$started = (Get-Location).ProviderPath
$env:PYTHONIOENCODING = 'utf-8'
$given = @($args | ForEach-Object { [string]$_ })
$json = if ($given.Count -eq 0) { '[]' } else { '[' + (($given | ForEach-Object { ConvertTo-Json -Compress -InputObject $_ }) -join ',') + ']' }
$env:SANDWICH_AGENT_ARGS = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json))  # words reach the program exactly as given
$env:SANDWICH_AGENT_STARTED = $started
Push-Location -LiteralPath $Product
try { & $python -m sandwich_studio agent --from-launcher; $code = $LASTEXITCODE } finally { Pop-Location; Remove-Item Env:SANDWICH_AGENT_ARGS, Env:SANDWICH_AGENT_STARTED -ErrorAction SilentlyContinue }
exit $code
