# Start Sandwich Studio by double-click: Start-Sandwich-Studio.cmd calls this. It starts the ACTIVE version (UPGRADE.md), or this
# one if none is recorded, for the comic next to it or the one the HUMAN names. It installs, stops and changes nothing.
$ErrorActionPreference = 'Stop'
function Stop-Here($text) { Write-Host ''; Write-Host $text; exit 2 }
$given = ''
if ($args.Count -gt 0) { $given = [string]$args[0] }
try {
  $product = [IO.Path]::GetDirectoryName($PSScriptRoot)
  $studioHome = [IO.Path]::GetDirectoryName($product)
  $install = $product
  $file = [IO.Path]::Combine($studioHome, 'ACTIVE_STUDIO.json')
} catch { Stop-Here 'The Sandwich Studio folder is not in a usable place. Unpack it in a folder of its own.' }
if ([IO.File]::Exists($file)) {
  try { $folder = ([IO.File]::ReadAllText($file) | ConvertFrom-Json).active.folder } catch { $folder = $null }
  if (-not $folder -or $folder -notmatch '^[A-Za-z0-9]([A-Za-z0-9_ .()-]*[A-Za-z0-9_)])?$') { Stop-Here 'ACTIVE_STUDIO_FILE_DAMAGED: nothing was started. See UPGRADE.md.' }
  $install = [IO.Path]::Combine($studioHome, $folder)
}
$python = [IO.Path]::Combine($install, '.venv\Scripts\python.exe')
if (-not [IO.File]::Exists($python)) { Stop-Here ('Sandwich Studio is not installed yet in ' + [IO.Path]::GetFileName($install) + '. See INSTALL-HUMAN.md in that folder.') }
if (-not [IO.File]::Exists([IO.Path]::Combine($install, 'sandwich_studio\launch.py'))) { Stop-Here ('The active version, ' + [IO.Path]::GetFileName($install) + ', cannot be started by double-click. Use scripts\start-studio.ps1 (UPGRADE.md).') }
$words = @('-m', 'sandwich_studio', 'open', '--home', $studioHome)
if ($given) {
  try { $given = [IO.Path]::GetFullPath($given) } catch { Stop-Here 'PROJECT_NOT_FOUND: the folder name is not usable.' }
  if (-not [IO.Directory]::Exists($given)) { Stop-Here 'PROJECT_NOT_FOUND: name the folder of your comic.' }
  if ($given -ne [IO.Path]::GetPathRoot($given)) { $given = $given.TrimEnd('\', '/') }
  $words += @('--project', $given)
}
$code = 2
try {
  $env:PYTHONIOENCODING = 'utf-8'
  Set-Location -LiteralPath $install
  $ErrorActionPreference = 'Continue'
  & $python @words
  $code = $LASTEXITCODE
} catch { Write-Host 'Sandwich Studio did not start. Run scripts\install-windows.ps1 again (INSTALL-HUMAN.md).' }
if ($null -eq $code) { $code = 2 }
exit $code
