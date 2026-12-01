param([string]$Tag = 'fx1', [int]$MaxNew = 128, [string]$Model = 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf', [string]$Tokens = 'D:\perf500k\fixtures\ids-smoke2k.txt', [string]$Modes = 'plain,nsys', [int]$TimeoutMin = 10, [string]$More = '')
$ProgressPreference='SilentlyContinue'
$w = 'D:\perf500k-v3'
New-Item -ItemType Directory -Force -Path "$w\runs" | Out-Null
foreach ($f in "$w\runs\$Tag.result.json", "$w\runs\$Tag.progress.txt", "$w\runs\$Tag.console.txt") { if (Test-Path $f) { Remove-Item $f -Force } }
$cmd = "cmd.exe /c `"C:\Python313\python.exe $w\v3s_run.py --tag $Tag --model $Model --tokens $Tokens --max-new $MaxNew --modes $Modes --timeout-min $TimeoutMin --out-dir $w\runs $More > $w\runs\$Tag.console.txt 2>&1`""
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $w }
"started $Tag detached at $(Get-Date -Format 'HH:mm:ss'), return=$($r.ReturnValue)"
"charger power changes so far today: $(@(Get-WinEvent -FilterHashtable @{LogName='System'; Id=105; StartTime=(Get-Date).Date} -ErrorAction SilentlyContinue).Count)"
"before: $((Get-Content D:\FanControl\status.json -Raw))"
