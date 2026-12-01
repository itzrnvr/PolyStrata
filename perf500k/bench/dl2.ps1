$ProgressPreference='SilentlyContinue'
'--- probe-headers.txt ---'
Get-Content D:\perf500k\staging\probe-headers.txt -ErrorAction SilentlyContinue | Select-Object -First 25
'--- hf-tree.json (first 800 chars) ---'
(Get-Content D:\perf500k\staging\hf-tree.json -Raw -ErrorAction SilentlyContinue).Substring(0, [Math]::Min(800, (Get-Content D:\perf500k\staging\hf-tree.json -Raw -ErrorAction SilentlyContinue).Length))
'--- partial size now ---'
$p = 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf.partial'
if (Test-Path $p) { (Get-Item $p).Length }
Start-Sleep -Seconds 45
'--- partial size after 45s ---'
if (Test-Path $p) { (Get-Item $p).Length }
'--- curl command line ---'
Get-CimInstance Win32_Process -Filter "Name='curl.exe'" | Select-Object -ExpandProperty CommandLine
