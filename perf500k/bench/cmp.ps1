$ProgressPreference='SilentlyContinue'
$new = 'D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$old = 'D:\PolyStrata-deploy\engine\strata-poly.exe'
foreach ($e in @($old, $new)) {
  "=== $e ==="
  $o = & $e --help 2>&1
  "exit=$LASTEXITCODE lines=$($o.Count)"
  ($o | Select-Object -First 4) -join ' | '
}
'--- build dir exe list ---'
Get-ChildItem D:\PolyStrata-500k\engine\build-500k\*.exe | Select-Object Name,Length,LastWriteTime | Format-Table -AutoSize
'--- event log: application errors (last 10) ---'
Get-WinEvent -FilterHashtable @{LogName='Application'; Level=2} -MaxEvents 10 -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'strata-poly' } | Select-Object TimeCreated,Id,@{n='msg';e={$_.Message.Substring(0,[Math]::Min(300,$_.Message.Length))}} | Format-List
