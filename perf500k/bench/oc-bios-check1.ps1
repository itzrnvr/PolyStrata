$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
function Raw($a) {
  $job = Start-Job -ArgumentList $om, $a -ScriptBlock { param($om, $a) & $om ("-Bios", $a) 2>&1 | ForEach-Object { "$_" } }
  $done = Wait-Job $job -Timeout 25
  if (-not $done) { Stop-Job $job -ErrorAction SilentlyContinue; Remove-Job $job -Force -ErrorAction SilentlyContinue; return @('no answer in 25 s') }
  $t = @(Receive-Job $job); Remove-Job $job -Force -ErrorAction SilentlyContinue
  Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'" | Where-Object { $_.CommandLine -match '-Bios' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  return $t
}
"$(Get-Date -Format 'HH:mm:ss')  raw firmware read FanLevel:"
Raw 'FanLevel' | Where-Object { "$_" -notmatch '^\s+at |^System\.Management|^\s*$' } | Select-Object -First 10 | ForEach-Object { '   ' + "$_".Trim().Substring(0, [Math]::Min(140, "$_".Trim().Length)) }
'--- raw firmware read FanCount ---'
Raw 'FanCount' | Where-Object { "$_" -notmatch '^\s+at |^System\.Management|^\s*$' } | Select-Object -First 6 | ForEach-Object { '   ' + "$_".Trim().Substring(0, [Math]::Min(140, "$_".Trim().Length)) }
'--- what OmenMon log says about BIOS / WMI (last lines mentioning BIOS or WMI) ---'
$logs = Get-ChildItem 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release' -File -Include *.log,*.txt -Recurse -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 4
$logs | ForEach-Object { "log: $($_.Name) $($_.LastWriteTime.ToString('MM-dd HH:mm:ss')) $([int]($_.Length/1KB)) KB" }
$latest = $logs | Select-Object -First 1
if ($latest) { Select-String -Path $latest.FullName -Pattern 'WMI|BIOS|Bios|Exception' -ErrorAction SilentlyContinue | Select-Object -Last 8 | ForEach-Object { "   $($_.Line.Substring(0, [Math]::Min(150, $_.Line.Length)))" } }
'--- OMEN package folder gone? ---'
"WindowsApps OMENCommandCenter present: $(Test-Path 'C:\Program Files\WindowsApps\AD2F1837.OMENCommandCenter_1101.2611.2.0_x64__v10z8vjag6ke6')"
'OmenDash status: ' + (Get-Content D:\FanControl\status.json -Raw -ErrorAction SilentlyContinue)
'=== END ==='
