$ProgressPreference='SilentlyContinue'
& 'D:\perf500k\run-arm.ps1' -Exe 'D:\PolyStrata-500k\engine\build-500k\strata-poly.exe' -Model 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf' -Tokens 'D:\perf500k\fixtures\ids-smoke2k.txt' -MaxNew 64 -Tag 'v3-smoke2k-nozha' -TimeoutMin 15 -Profile 'D:\perf500k\profiles\expert-profile-frozen.txt' -NoZha
