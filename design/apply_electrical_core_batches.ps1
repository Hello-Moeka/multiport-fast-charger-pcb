$ErrorActionPreference = 'Stop'
$batchFiles = @(
  'apply_electrical_core_batch_00.js'
  'apply_electrical_core_batch_01.js'
  'apply_electrical_core_batch_02.js'
  'apply_electrical_core_batch_03.js'
  'apply_electrical_core_batch_04.js'
  'apply_electrical_core_batch_05.js'
  'apply_electrical_core_batch_06.js'
  'apply_electrical_core_batch_07.js'
  'apply_electrical_core_batch_08.js'
  'apply_electrical_core_batch_09.js'
  'apply_electrical_core_batch_10.js'
  'apply_electrical_core_batch_11.js'
  'apply_electrical_core_batch_12.js'
  'apply_electrical_core_batch_13.js'
  'apply_electrical_core_batch_14.js'
  'apply_electrical_core_batch_15.js'
  'apply_electrical_core_batch_16.js'
  'apply_electrical_core_batch_17.js'
  'apply_electrical_core_batch_18.js'
  'apply_electrical_core_batch_19.js'
  'apply_electrical_core_batch_20.js'
  'apply_electrical_core_batch_21.js'
  'apply_electrical_core_batch_22.js'
  'apply_electrical_core_batch_23.js'
  'apply_electrical_core_batch_24.js'
  'apply_electrical_core_batch_25.js'
  'apply_electrical_core_batch_26.js'
  'apply_electrical_core_batch_27.js'
  'apply_electrical_core_batch_28.js'
  'apply_electrical_core_batch_29.js'
  'apply_electrical_core_batch_30.js'
  'apply_electrical_core_batch_31.js'
  'apply_electrical_core_batch_32.js'
  'apply_electrical_core_batch_33.js'
  'apply_electrical_core_batch_34.js'
  'apply_electrical_core_batch_35.js'
  'apply_electrical_core_batch_36.js'
  'apply_electrical_core_batch_37.js'
  'apply_electrical_core_batch_38.js'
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
