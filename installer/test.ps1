# Install the program, use it, and remove it again. For GitHub Actions, where nothing can break
param([Parameter(Mandatory)] [string] $Setup)
$ErrorActionPreference = 'Stop'
$env:BUSINESS_FINDER_FOLDER = Join-Path $env:RUNNER_TEMP 'lists'
# No Python anywhere: that is what the installer is for
$env:Path = "$env:SystemRoot\System32;$env:SystemRoot"
$app = Join-Path $env:LOCALAPPDATA 'Programs\Business Finder'
$site = 'http://127.0.0.1:5117'

Start-Process $Setup -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/TASKS=desktop' -Wait
if (-not (Test-Path "$app\BusinessFinder.exe")) { throw 'It is not installed' }
$icon = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Business Finder.lnk'
if (-not (Test-Path $icon)) { throw 'There is no icon on the desktop' }

Start-Process "$app\BusinessFinder.exe"
foreach ($second in 1..60) {
  Start-Sleep 1
  try { $page = Invoke-WebRequest $site -UseBasicParsing -TimeoutSec 5; break } catch { }
}
if ($page.Content -notmatch 'Find businesses') { throw 'The program does not start' }
"Started after $second s"

$from = @{ Origin = $site }
$form = @{ city = 'Ely, Cambridgeshire, UK'; kind = 'bakery' }
Invoke-WebRequest "$site/search" -Method Post -Body $form -Headers $from -UseBasicParsing | Out-Null
do { Start-Sleep 3; $state = Invoke-RestMethod "$site/progress" } while ($state.running)
"Search: $($state.message) $($state.error)"
if ($state.message -notmatch '^Ready') { throw 'The search did not work' }

Get-Process BusinessFinder | Stop-Process -Force
Start-Sleep 2
Start-Process "$app\unins000.exe" -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait
Start-Sleep 5
if (Test-Path "$app\BusinessFinder.exe") { throw 'It is not removed' }
if (-not (Test-Path "$env:BUSINESS_FINDER_FOLDER\app.db")) { throw 'The lists are gone' }
'Installed, used and removed. The lists are still there'
