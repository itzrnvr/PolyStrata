$ProgressPreference='SilentlyContinue'
$url='https://huggingface.co/nokeepai/Inkling-2-Mini-Unbound-GGUF/resolve/main/Inkling-2-Mini-Unbound-v3-IQ3_M.gguf'
'--- curl version ---'
& curl.exe --version | Select-Object -First 1
'--- a 1 MiB range fetch, verbose headers ---'
& curl.exe -sL -r 0-1048575 -o D:\perf500k\staging\probe1.bin -w "http=%{http_code} size=%{size_download} time=%{time_total} speed=%{speed_download}`n" $url
(Get-Item D:\perf500k\staging\probe1.bin -ErrorAction SilentlyContinue).Length
'--- do the running curls have any output? ---'
Get-CimInstance Win32_Process -Filter "Name='curl.exe'" | Select-Object -First 1 -ExpandProperty CommandLine
