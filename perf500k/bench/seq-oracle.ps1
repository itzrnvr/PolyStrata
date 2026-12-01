$ProgressPreference='SilentlyContinue'
$env:STRATA_ORACLE_TAP = 'D:\perf500k\runs\iq3m-oracle-taps.bin'
& 'D:\perf500k\run-arm.ps1' -Exe 'D:\PolyStrata-500k\engine\build-500k\strata-poly.exe' -Model 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf' -Tokens 'D:\perf500k\fixtures\ids128k-diverse.txt' -MaxNew 2048 -Tag 'iq3m-oracle128k' -TimeoutMin 30 -Profile 'D:\perf500k\profiles\expert-profile-decode-rank.txt' -NoGraphs -Trace 'D:\perf500k\runs\iq3m-oracle-routes.csv'
'ALL DONE' | Set-Content 'D:\perf500k\runs\seq-oracle.done'
