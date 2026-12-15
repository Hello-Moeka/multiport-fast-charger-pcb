$ErrorActionPreference='Stop'
$batchFiles=@(
'fix_back_pad_orientation_00.js'
'fix_back_pad_orientation_01.js'
'fix_back_pad_orientation_02.js'
'fix_back_pad_orientation_03.js'
'fix_back_pad_orientation_04.js'
'fix_back_pad_orientation_05.js'
'fix_back_pad_orientation_06.js'
'fix_back_pad_orientation_07.js'
'fix_back_pad_orientation_08.js'
'fix_back_pad_orientation_09.js'
'fix_back_pad_orientation_10.js'
'fix_back_pad_orientation_11.js'
'fix_back_pad_orientation_12.js'
'fix_back_pad_orientation_13.js'
'fix_back_pad_orientation_14.js'
'fix_back_pad_orientation_15.js'
'fix_back_pad_orientation_16.js'
'fix_back_pad_orientation_17.js'
'fix_back_pad_orientation_18.js'
'fix_back_pad_orientation_19.js'
'fix_back_pad_orientation_20.js'
)
$index=0
foreach($batchFile in $batchFiles){
 $index++
 $out=Join-Path $PSScriptRoot ($batchFile.Replace('.js','.json'))
 & (Join-Path $PSScriptRoot 'eda_request.ps1') -CodePath (Join-Path $PSScriptRoot $batchFile) -OutputPath $out -TimeoutSec 45 | Out-Null
 $r=Get-Content -Raw -LiteralPath $out | ConvertFrom-Json
 if(-not $r.success){throw ('Orientation batch failed '+$batchFile)}
 Write-Output ('Corrected back batch '+$index+'/'+$batchFiles.Count)
}
