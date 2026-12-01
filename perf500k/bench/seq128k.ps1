$ProgressPreference='SilentlyContinue'
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$model='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf'
$tokens='D:\perf500k\smoke\ids128k.txt'
$prof='D:\perf500k\profiles\expert-profile-frozen.txt'
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens $tokens -MaxNew 2048 -Tag 'ladder128k-frozen' -TimeoutMin 25 -Profile $prof
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens $tokens -MaxNew 2048 -Tag 'ladder128k-natural' -TimeoutMin 25 -Profile ''
'ALL DONE' | Set-Content D:\perf500k\runs\seq128k.done
