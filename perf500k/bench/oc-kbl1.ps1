$ProgressPreference='SilentlyContinue'
$om = 'C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.exe'
function Raw($a) {
  $job = Start-Job -ArgumentList $om, $a -ScriptBlock { param($om, $a) & $om ("-Bios", $a) 2>&1 | ForEach-Object { "$_" } }
  $done = Wait-Job $job -Timeout 25
  if (-not $done) { Stop-Job $job -ErrorAction SilentlyContinue; Remove-Job $job -Force -ErrorAction SilentlyContinue; return @('no answer in 25 s') }
  $t = @(Receive-Job $job); Remove-Job $job -Force -ErrorAction SilentlyContinue
  Get-CimInstance Win32_Process -Filter "Name='OmenMon.exe'" | Where-Object { $_.CommandLine -match '-Bios' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  return @($t | Where-Object { "$_" -notmatch '^\s+at |^System\.Management|^\s*$|Version 0' } | ForEach-Object { "$_".Trim().Substring(0, [Math]::Min(150, "$_".Trim().Length)) })
}
'=== now ==='
Raw 'KbdType HasBacklight Backlight Color' | ForEach-Object { '   ' + $_ }
'=== switch the backlight on ==='
Raw 'Backlight=1' | ForEach-Object { '   ' + $_ }
Start-Sleep -Seconds 2
'=== read back ==='
Raw 'Backlight' | ForEach-Object { '   ' + $_ }
if (-not ((Raw 'Backlight') -match 'On')) {
  'the flag 1 did not take; trying other spellings'
  foreach ($f in 'On','true','0xE4','228') { "trying Backlight=$f"; Raw "Backlight=$f" | ForEach-Object { '   ' + $_ }; Start-Sleep -Seconds 1; $r = (Raw 'Backlight') -join ' '; "   read back: $r"; if ($r -match 'On') { break } }
}
'=== lighting settings in OmenMon.xml ==='
Select-String -Path C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.xml -Pattern 'Backlight|Color|Anim|Kbd' | Select-Object -First 14 | ForEach-Object { "L$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(150, $_.Line.Trim().Length)))" }
'=== lighting processes ==='
Get-Process -Name LightStudioHelper,LightStudio-background,HPDisplayCenter -ErrorAction SilentlyContinue | ForEach-Object { "$($_.Name) pid=$($_.Id)" }
'=== END ==='
