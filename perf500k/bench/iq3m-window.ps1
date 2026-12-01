$ProgressPreference='SilentlyContinue'
$model='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf'
$expect='2B342FE2419378758FE19D4E8AC39792EB8A9778090588766567D9D8F4D8727B'
$h=(Get-FileHash $model -Algorithm SHA256).Hash
"MODEL_SHA256 $h"
"EXPECTED     $expect"
"MATCH $($h -eq $expect)"
if ($h -ne $expect) { 'HASH_MISMATCH - not running the arms'; exit 1 }
'--- stopping the deploy ---'
& powershell -NoProfile -ExecutionPolicy Bypass -File D:\PolyStrata-deploy\stop.ps1
'--- acquiring the window ---'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action acquire -Owner lane-perf500k -Purpose 'PolyStrata-500k IQ3M readiness+pilot' -Minutes 24 -Port 8091
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
'--- launching the arms ---'
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\perf500k\seq-iq3m.ps1'; CurrentDirectory = 'D:\perf500k' }
"arms launched pid=$($r.ProcessId)"
