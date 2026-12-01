$ProgressPreference='SilentlyContinue'
& C:\Python313\python.exe D:\perf500k\checktrunc.py
'--- sha256 of the v3 file ---'
$h = (Get-FileHash 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf' -Algorithm SHA256).Hash
"v3 sha256: $h"
