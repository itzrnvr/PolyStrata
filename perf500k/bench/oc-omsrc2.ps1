$ProgressPreference='SilentlyContinue'
$files = 'D:\OmenMon-src\App\Gui\GuiTrayQueue.cs','D:\OmenMon-src\Hardware\Fan.cs','D:\OmenMon-src\Hardware\FanArray.cs','D:\OmenMon-src\Hardware\Ec.cs','D:\OmenMon-src\Hardware\PlatformComponent.cs'
foreach ($f in $files) { $i = Get-Item $f -ErrorAction SilentlyContinue; if ($i) { "$($i.FullName.Substring(12))  $($i.Length) bytes  $($i.LastWriteTime.ToString('MM-dd HH:mm'))" } }
'=== seat and duty code in the custom OmenMon (file:line) ==='
Select-String -Path $files -Pattern 'Seat|Duty|RestoreTo|restore_to|HoldS|CutS|RightFan|\bRpm2\b|SetLevel|SetSpeed|ForceOff|KeepOff|LockFan|PinFan' -ErrorAction SilentlyContinue | Select-Object -First 60 | ForEach-Object { "$($_.Path.Substring(21)):$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(140, $_.Line.Trim().Length)))" }
'=== register names used for fans in EcData / platform tables ==='
Select-String -Path D:\OmenMon-src\Hardware\EcData.cs,D:\OmenMon-src\Hardware\Platform*.cs -Pattern 'SFAN|SRP1|SRP2|OMCC|PDUT|DUT|PWM|RPM1|RPM2|0x95|0x33|0xF[0-9A-F]\b' -ErrorAction SilentlyContinue | Select-Object -First 30 | ForEach-Object { "$($_.Path.Substring(21)):$($_.LineNumber): $($_.Line.Trim().Substring(0, [Math]::Min(130, $_.Line.Trim().Length)))" }
'=== END ==='
