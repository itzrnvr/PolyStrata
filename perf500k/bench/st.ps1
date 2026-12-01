$ProgressPreference='SilentlyContinue'
$p='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf.partial'
if (Test-Path $p) { "IQ3_M v2.1 download: $([math]::Round((Get-Item $p).Length/1GB,2)) GB / 12.35 GB" }
if (Test-Path D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf) { "FINAL FILE PRESENT: $([math]::Round((Get-Item 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf').Length/1GB,2)) GB" }
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1KB
