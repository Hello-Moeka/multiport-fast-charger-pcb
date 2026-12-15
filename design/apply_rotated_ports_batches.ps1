$ErrorActionPreference = 'Stop'
$batchFiles = @(
  'apply_rotated_ports_batch_00.js'
  'apply_rotated_ports_batch_01.js'
  'apply_rotated_ports_batch_02.js'
  'apply_rotated_ports_batch_03.js'
  'apply_rotated_ports_batch_04.js'
  'apply_rotated_ports_batch_05.js'
  'apply_rotated_ports_batch_06.js'
  'apply_rotated_ports_batch_07.js'
  'apply_rotated_ports_batch_08.js'
  'apply_rotated_ports_batch_09.js'
  'apply_rotated_ports_batch_10.js'
  'apply_rotated_ports_batch_11.js'
  'apply_rotated_ports_batch_12.js'
  'apply_rotated_ports_batch_13.js'
  'apply_rotated_ports_batch_14.js'
  'apply_rotated_ports_batch_15.js'
  'apply_rotated_ports_batch_16.js'
  'apply_rotated_ports_batch_17.js'
  'apply_rotated_ports_batch_18.js'
  'apply_rotated_ports_batch_19.js'
  'apply_rotated_ports_batch_20.js'
  'apply_rotated_ports_batch_21.js'
  'apply_rotated_ports_batch_22.js'
  'apply_rotated_ports_batch_23.js'
  'apply_rotated_ports_batch_24.js'
)
$index=0
foreach ($batchFile in $batchFiles) {
 $index++
 $outputPath = Join-Path $PSScriptRoot ($batchFile.Replace('.js','.json'))
 & (Join-Path $PSScriptRoot 'eda_request.ps1') -CodePath (Join-Path $PSScriptRoot $batchFile) -OutputPath $outputPath -TimeoutSec 45 | Out-Null
 $response = Get-Content -Raw -LiteralPath $outputPath | ConvertFrom-Json
 if (-not $response.success) { throw ('Native layout batch failed: '+$batchFile+' '+($response | ConvertTo-Json -Compress -Depth 5)) }
 Write-Output ('Applied batch '+$index+'/'+$batchFiles.Count+': '+($response.result.updated -join ', '))
}
