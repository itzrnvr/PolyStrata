$ProgressPreference='SilentlyContinue'
'=== D:\PolyStrata-v3 against D:\PolyStrata-500k (same commit; 500k also carries the oracle-tap patch) ==='
foreach ($f in 'main.cpp','engine.cpp','engine.hpp','inkling2.cpp','inkling2.hpp','inkling2_zha.cu') {
  $a = Get-Content "D:\PolyStrata-v3\engine\src\poly\$f"; $b = Get-Content "D:\PolyStrata-500k\engine\src\poly\$f"
  $d = @(Compare-Object $a $b)
  $only500 = @($d | Where-Object { $_.SideIndicator -eq '=>' })
  $onlyv3 = @($d | Where-Object { $_.SideIndicator -eq '<=' })
  $tap = @($only500 | Where-Object { $_.InputObject -match 'ORACLE_TAP|oracle|tap_|Tap' }).Count
  "{0,-18} lines only in 500k: {1,4} (about the tap: {2,4})   only in v3: {3,3}" -f $f, $only500.Count, $tap, $onlyv3.Count
  if ($onlyv3.Count -gt 0) { $onlyv3 | Select-Object -First 3 | ForEach-Object { '      v3 only: ' + $_.InputObject.Trim().Substring(0, [Math]::Min(110, $_.InputObject.Trim().Length)) } }
  if ($only500.Count -gt $tap) { $only500 | Where-Object { $_.InputObject -notmatch 'ORACLE_TAP|oracle|tap_|Tap' } | Select-Object -First 3 | ForEach-Object { '      500k only: ' + $_.InputObject.Trim().Substring(0, [Math]::Min(110, $_.InputObject.Trim().Length)) } }
}
"my exe: $((Get-Item D:\PolyStrata-v3\engine\build-v3\strata-poly.exe).LastWriteTime.ToString('MM-dd HH:mm:ss'))  sha256 $((Get-FileHash D:\PolyStrata-v3\engine\build-v3\strata-poly.exe -Algorithm SHA256).Hash.Substring(0,8))"
"500k exe: sha256 $((Get-FileHash D:\PolyStrata-500k\engine\build-500k\strata-poly.exe -Algorithm SHA256).Hash.Substring(0,8))"
'=== END ==='
