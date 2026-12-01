$ProgressPreference='SilentlyContinue'
# the stuck parallel download is useless; stop it
Get-CimInstance Win32_Process -Filter "Name='curl.exe'" | Where-Object { $_.CommandLine -match 'v3-IQ3_M' } | ForEach-Object { "killing curl pid=$($_.ProcessId)"; Stop-Process -Id $_.ProcessId -Force }
$f='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf'
$size=(Get-Item $f).Length
$blk=65536
$fs=[IO.File]::OpenRead($f)
$sha=[System.Security.Cryptography.SHA256]::Create()
$seen=@{}
$dups=@()
$zeros=@()
$buf=New-Object byte[] $blk
$i=0
while ($true) {
  $r=$fs.Read($buf,0,$blk)
  if ($r -le 0) { break }
  $allzero=$true
  for ($k=0; $k -lt $r; $k+=4096) { if ($buf[$k] -ne 0 -or $buf[$k+1] -ne 0 -or $buf[$k+2] -ne 0 -or $buf[$k+3] -ne 0) { $allzero=$false; break } }
  if ($allzero) { $zeros += $i }
  $h=[BitConverter]::ToString($sha.ComputeHash($buf,0,$r)).Replace('-','')
  if ($seen.ContainsKey($h)) { $dups += ,@($i,$seen[$h]) } else { $seen[$h]=$i }
  $i++
}
$fs.Close()
"blocks: $i   unique hashes: $($seen.Count)   duplicate pairs: $($dups.Count)   zero blocks: $($zeros.Count)"
if ($dups.Count -gt 0) { 'duplicate block pairs (index, first occurrence):'; $dups | Select-Object -First 10 | ForEach-Object { "  $($_[0]) <-> $($_[1])" } }
if ($zeros.Count -gt 0) { "zero blocks at indices: $($zeros[0]) .. $($zeros[-1]) (count $($zeros.Count))" }
