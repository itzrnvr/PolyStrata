$ProgressPreference='SilentlyContinue'
$p='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf.partial'
if (Test-Path $p) { "partial: $([math]::Round((Get-Item $p).Length/1GB,2)) GB / 12.35 GB" }
if (Test-Path D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf) { "FINAL: $([math]::Round((Get-Item 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf').Length/1GB,2)) GB" }
if (Test-Path D:\perf500k\staging\gguf-download.done) { 'marker: ' + (Get-Content D:\perf500k\staging\gguf-download.done) }
