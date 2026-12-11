param(
  [Parameter(Mandatory=$true)]
  [ValidateSet("artist","resources","schedule","assignments","gateway")]
  [string]$Service
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:PYTHONPATH = $Root
switch ($Service) {
  "artist" { Set-Location "$Root\services\artist-service"; python -m app.main }
  "resources" { Set-Location "$Root\services\resource-service"; python -m app.main }
  "schedule" { Set-Location "$Root\services\schedule-service"; python -m app.main }
  "assignments" { Set-Location "$Root\services\assignment-service"; python -m app.main }
  "gateway" { Set-Location $Root; python -m api.gateway.main }
}
