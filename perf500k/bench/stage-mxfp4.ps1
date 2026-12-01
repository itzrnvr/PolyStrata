$ProgressPreference='SilentlyContinue'
$dst='D:\models\inkling-unbound\Inkling-2-Mini-MXFP4_MOE.gguf'
$url='https://huggingface.co/hoodllm/Inkling-2-Mini-BenchPack/resolve/main/Inkling-2-Mini-MXFP4_MOE.gguf'
$free=(Get-PSDrive D).Free/1GB
"D free GiB: $([math]::Round($free,1))"
if (Test-Path $dst) { "already present: $([math]::Round((Get-Item $dst).Length/1GB,2)) GB"; exit 0 }
$bat = @'
@echo off
set LOG=D:\perf500k\staging\mxfp4-download.log
echo START %DATE% %TIME% > "%LOG%"
curl.exe -L -C - --retry 10 --retry-delay 10 --retry-all-errors --connect-timeout 30 -sS -o "D:\models\inkling-unbound\Inkling-2-Mini-MXFP4_MOE.gguf.partial" "https://huggingface.co/hoodllm/Inkling-2-Mini-BenchPack/resolve/main/Inkling-2-Mini-MXFP4_MOE.gguf" >> "%LOG%" 2>&1
set RC=%ERRORLEVEL%
echo CURL_EXIT=%RC% >> "%LOG%"
if %RC%==0 move /Y "D:\models\inkling-unbound\Inkling-2-Mini-MXFP4_MOE.gguf.partial" "D:\models\inkling-unbound\Inkling-2-Mini-MXFP4_MOE.gguf" >> "%LOG%" 2>&1
echo %RC% > D:\perf500k\staging\mxfp4-download.done
'@
New-Item -ItemType Directory -Force -Path D:\perf500k\staging | Out-Null
Set-Content -Path D:\perf500k\stage-mxfp4.bat -Value $bat -Encoding ASCII
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine='cmd.exe /c D:\perf500k\stage-mxfp4.bat'; CurrentDirectory='D:\perf500k' }
"download launched pid=$($r.ProcessId)"
