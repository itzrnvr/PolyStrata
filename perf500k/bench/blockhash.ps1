$ProgressPreference='SilentlyContinue'
$f='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf'
$size=(Get-Item $f).Length; $start=11977632; $n=12; $blk=65536
$span=[math]::Floor(($size-$start-$blk)/($n-1))
for ($k=0; $k -lt $n; $k++) {
  $off = $start + $k*$span
  $fs=[IO.File]::OpenRead($f); $fs.Seek($off,'Begin') | Out-Null
  $buf=New-Object byte[] $blk; $read=$fs.Read($buf,0,$blk); $fs.Close()
  $sha=[System.Security.Cryptography.SHA256]::Create().ComputeHash($buf)
  "$off $read $([BitConverter]::ToString($sha).Replace('-','').ToLower())"
}
