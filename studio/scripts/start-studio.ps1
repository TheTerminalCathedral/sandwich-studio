# Start the ACTIVE Sandwich Studio version for one project (see UPGRADE.md).
#   powershell -ExecutionPolicy Bypass -File scripts\start-studio.ps1 -Project "..\My Comic" [-Port 47870] [-StudioHome "..\.."]
# It reads ACTIVE_STUDIO.json in the home folder (the folder that holds the installed versions) and starts that
# version. It changes nothing, installs nothing and stops nothing. (Words are read by hand so that every message is ours.)
$ErrorActionPreference = 'Stop'
function Stop-Here($text) { Write-Host $text; exit 2 }
$usage = 'USAGE: scripts\start-studio.ps1 -Project "<project folder>" [-Port 47870] [-StudioHome "<folder>"]'
# "C:\My Comic\" reaches a script as C:\My Comic" because \" means a quote character to Windows programs. A folder name
# never holds one, so the folder is known. Plain words behind it are read on; anything less certain is refused.
$words = @(); $n = 0
foreach ($a in $args) {
  $a = [string]$a; $n++; $q = $a.IndexOf('"')
  if ($q -lt 0) { $words += $a; continue }
  $rest = $a.Substring($q + 1).Trim()
  if ($a.IndexOf('"', $q + 1) -ge 0 -or ($rest -and ($n -ne $args.Count -or $rest -notmatch '^(-Project|-Port|-StudioHome) [^ ]+( (-Project|-Port|-StudioHome) [^ ]+)*$'))) { Stop-Here 'PATH_QUOTES_UNCLEAR: nothing was started. Leave out the last \ of the folder, for example -Project "C:\My Comic"' }
  $words += $a.Substring(0, $q) + '\'
  if ($rest) { $words += $rest.Split(' ') }
}
$given = @{}; $i = 0
while ($i -lt $words.Count) {
  $name = [string]$words[$i]
  if ($name -notin @('-Project', '-Port', '-StudioHome') -or $i + 1 -ge $words.Count -or $given.ContainsKey($name)) { Stop-Here $usage }
  $given[$name] = [string]$words[$i + 1]; $i += 2
}
$Project = $given['-Project']; $StudioHome = $given['-StudioHome']; $Port = $given['-Port']
if (-not $Project) { Stop-Here 'PROJECT_REQUIRED: scripts\start-studio.ps1 -Project "<project folder>"' }
if (-not $Port) { $Port = '47870' }
if ($Port -notmatch '^[0-9]{1,5}$' -or [int]$Port -lt 1024 -or [int]$Port -gt 65534) { Stop-Here 'PORT_INVALID: -Port needs a number from 1024 to 65534' }
try {
  $Product = [IO.Path]::GetDirectoryName($PSScriptRoot)
  if (-not $StudioHome) { $StudioHome = [IO.Path]::GetDirectoryName($Product) }
  $StudioHome = [IO.Path]::GetFullPath([IO.Path]::Combine((Get-Location).ProviderPath, $StudioHome))
  $file = [IO.Path]::Combine($StudioHome, 'ACTIVE_STUDIO.json')
} catch { Stop-Here 'STUDIO_HOME_INVALID: -StudioHome is not a usable folder name' }
if (-not [IO.File]::Exists($file)) { Stop-Here 'NO_ACTIVE_VERSION_RECORDED: start a version directly with: .venv\Scripts\python -m sandwich_studio serve --project <project>' }
try { $folder = ([IO.File]::ReadAllText($file) | ConvertFrom-Json).active.folder } catch { $folder = $null }
if (-not $folder -or $folder -notmatch '^[A-Za-z0-9]([A-Za-z0-9_ .()-]*[A-Za-z0-9_)])?$') { Stop-Here 'ACTIVE_STUDIO_FILE_DAMAGED: nothing was started' }
$install = [IO.Path]::Combine($StudioHome, $folder)
$python = [IO.Path]::Combine($install, '.venv\Scripts\python.exe')
if (-not [IO.File]::Exists($python)) { Stop-Here "ACTIVE_VERSION_NOT_INSTALLED: run scripts\install-windows.ps1 in $folder" }
try { $projectPath = [IO.Path]::GetFullPath([IO.Path]::Combine((Get-Location).ProviderPath, $Project)) } catch { Stop-Here 'PROJECT_NOT_FOUND' }
if (-not [IO.Directory]::Exists($projectPath)) { Stop-Here 'PROJECT_NOT_FOUND' }
if ($projectPath -ne [IO.Path]::GetPathRoot($projectPath)) { $projectPath = $projectPath.TrimEnd('\', '/') }  # a last \ would swallow the quote behind it
$code = 2
try {
  Set-Location -LiteralPath $install
  Write-Host "Active version folder: $folder"
  $ErrorActionPreference = 'Continue'
  & $python -m sandwich_studio serve --project $projectPath --port $Port
  $code = $LASTEXITCODE
} catch { Write-Host "ACTIVE_VERSION_DID_NOT_START: run scripts\install-windows.ps1 in $folder again" }
if ($null -eq $code) { $code = 2 }
exit $code
