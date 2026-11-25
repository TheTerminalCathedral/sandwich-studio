# Sandwich Studio (public beta candidate) - local installation for Windows x64.
# Run from the product folder:  powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
# What it does (and nothing else): checks Python 3.12 and Node.js 20.9+, creates .venv inside this product folder,
# installs the hash-locked Python packages (requirements.txt) and the locked npm packages (package-lock.json), then runs
# the read-only doctor. It never touches your projects, reads no credentials and changes no system settings.
# It needs network access to PyPI and the npm registry once. Re-running it is safe (it reuses .venv).
$ErrorActionPreference = 'Continue'  # native tools write to stderr; every step checks its exit code instead
$Product = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Product
function Fail($code, $fix) { Write-Host "INSTALL_FAILED: $code"; Write-Host "Next step: $fix"; exit 2 }

if (-not [Environment]::Is64BitOperatingSystem) { Fail 'UNSUPPORTED_PLATFORM' 'Use 64-bit Windows.' }
$py = $null
foreach ($cand in @(@('py', '-3.12'), @('python'))) {
  $exe = Get-Command $cand[0] -ErrorAction SilentlyContinue
  if ($exe) {
    $probe = @($cand | Select-Object -Skip 1) + @('-c', 'import sys;print(sys.version_info[0],sys.version_info[1],sep=chr(46))')
    $v = & $exe.Source @probe 2>$null
    if ($v -eq '3.12') { $py = @($exe.Source) + @($cand | Select-Object -Skip 1); break }
  }
}
if (-not $py) { Fail 'MISSING_PREREQUISITE: Python 3.12' 'Install Python 3.12 (64-bit) from python.org, tick "Add python.exe to PATH", open a new terminal, run this again.' }
$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) { Fail 'MISSING_PREREQUISITE: Node.js' 'Install Node.js 20.9 or newer (LTS) from nodejs.org, open a new terminal, run this again.' }
$nv = (& $node.Source --version).TrimStart('v').Split('.')
if ([int]$nv[0] -lt 20 -or ([int]$nv[0] -eq 20 -and [int]$nv[1] -lt 9)) { Fail "MISSING_PREREQUISITE: Node.js 20.9+ (found $($nv -join '.'))" 'Install a newer Node.js LTS.' }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Fail 'MISSING_PREREQUISITE: npm' 'Reinstall Node.js with npm.' }

Write-Host "Product folder: $Product"
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
  Write-Host 'Creating .venv ...'
  $pyArgs = @($py | Select-Object -Skip 1) + @('-m', 'venv', '.venv')
  & $py[0] @pyArgs; if ($LASTEXITCODE) { Fail 'VENV_CREATION_FAILED' 'Check that Python 3.12 is installed correctly.' }
}
Write-Host 'Installing hash-locked Python packages ...'
& '.venv\Scripts\python.exe' -m pip install --disable-pip-version-check --require-hashes -r requirements.txt
if ($LASTEXITCODE) { Fail 'PYTHON_PACKAGES_FAILED' 'Check the network connection to pypi.org and run again.' }
Write-Host 'Installing locked npm packages ...'
& npm ci --no-audit --no-fund
if ($LASTEXITCODE) { Fail 'NPM_PACKAGES_FAILED' 'Check the network connection to registry.npmjs.org and run again.' }
Write-Host 'Running the read-only doctor ...'
& '.venv\Scripts\python.exe' -m sandwich_studio doctor
if ($LASTEXITCODE -eq 2) { Fail 'DOCTOR_FAILED_TO_RUN' 'See the message above.' }
Write-Host ''
if ($LASTEXITCODE -eq 1) { Write-Host 'Installed, but the doctor reports blocking problems (see "blocking" above). Fix them, then run: .venv\Scripts\python -m sandwich_studio doctor'; exit 1 }
Write-Host 'Installed. Next: create a project OUTSIDE this folder, for example:'
Write-Host '  .venv\Scripts\python -m sandwich_studio init --project "..\My Comic" --id MY_COMIC --name "My comic"'
Write-Host '  .venv\Scripts\python -m sandwich_studio serve --project "..\My Comic"'
