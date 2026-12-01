$p = Start-Process nvidia-smi -ArgumentList '-L' -NoNewWindow -PassThru -RedirectStandardOutput D:\perf500k\nv.txt -RedirectStandardError D:\perf500k\nverr.txt
if (-not $p.WaitForExit(25000)) { $p.Kill(); 'NVIDIA_SMI_HUNG' | Set-Content D:\perf500k\nvres.txt } else { "NVIDIA_SMI_OK rc=$($p.ExitCode)" | Set-Content D:\perf500k\nvres.txt }
