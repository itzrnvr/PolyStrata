$ProgressPreference='SilentlyContinue'
$f='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf'
$fs=[IO.File]::OpenRead($f)
$out=[IO.File]::Create('D:\perf500k\staging\v3samples.bin')
$buf=New-Object byte[] 65536
foreach ($line in [IO.File]::ReadAllLines('D:\perf500k\sample-offsets.txt')) {
  if (-not $line.Trim()) { continue }
  $off=[int64]($line -split ' ')[0]
  $fs.Seek($off,'Begin')|Out-Null
  $r=$fs.Read($buf,0,65536)
  $out.Write($buf,0,$r)
}
$out.Close(); $fs.Close()
"extracted $((Get-Item 'D:\perf500k\staging\v3samples.bin').Length) bytes"
