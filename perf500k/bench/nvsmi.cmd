@echo off
powershell -NoProfile -Command "$p = Start-Process nvidia-smi -ArgumentList '-L' -NoNewWindow -PassThru -RedirectStandardOutput D:\perf500k\nv.txt; if (-not $p.WaitForExit(20000)) { $p.Kill(); 'NVIDIA_SMI_HUNG' } else { 'NVIDIA_SMI_OK rc=' + $p.ExitCode }"
type D:\perf500k\nv.txt
