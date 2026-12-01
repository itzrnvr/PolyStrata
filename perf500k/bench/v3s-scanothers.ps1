$ProgressPreference='SilentlyContinue'
$py = 'C:\Python313\python.exe'
$m = 'D:\models\inkling-unbound'
$w = 'D:\perf500k-v3'
$jobs = @(
  @('iq2m', "$m\Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf"),
  @('v21iq3m', "$m\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf"),
  @('mxfp4', "$m\Inkling-2-Mini-MXFP4_MOE.gguf")
)
foreach ($j in $jobs) {
  $cmd = "cmd.exe /c set V3S_LOWPRI=1&& $py $w\v3s_pages.py `"$($j[1])`" $w\pages-$($j[0]).json $($j[0]) > $w\scan-$($j[0]).log 2>&1"
  $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $w }
  "launched scan $($j[0]) return=$($r.ReturnValue)"
  Start-Sleep -Milliseconds 300
}
"three scans started at $(Get-Date -Format 'HH:mm:ss') (idle priority, one core each, about 4 to 8 minutes)"
