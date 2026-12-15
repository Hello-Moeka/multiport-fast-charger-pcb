param(
  [Parameter(Mandatory=$true)][string]$CodePath,
  [Parameter(Mandatory=$true)][string]$OutputPath,
  [int]$TimeoutSec = 45
)
$ErrorActionPreference = 'Stop'
$edaHealth = Invoke-RestMethod -Uri 'http://127.0.0.1:49620/health' -TimeoutSec 3
if ($edaHealth.service -ne 'easyeda-bridge' -or -not $edaHealth.edaConnected) {
  throw 'Expected EasyEDA bridge is not connected.'
}
$edaCode = [System.IO.File]::ReadAllText((Resolve-Path -LiteralPath $CodePath).Path)
$edaPayload = @{ code=$edaCode; windowId=$edaHealth.activeWindowId } | ConvertTo-Json -Compress
$edaResult = Invoke-RestMethod -Uri 'http://127.0.0.1:49620/execute' -Method Post -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($edaPayload)) -TimeoutSec $TimeoutSec
$edaJson = $edaResult | ConvertTo-Json -Depth 80
[System.IO.File]::WriteAllText([System.IO.Path]::GetFullPath($OutputPath), $edaJson, [System.Text.UTF8Encoding]::new($false))
if ($edaResult.success -eq $false) { $edaJson } else { "Saved EDA response to $OutputPath (success=$($edaResult.success))" }
