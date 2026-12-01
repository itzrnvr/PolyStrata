$ProgressPreference='SilentlyContinue'
$url='https://huggingface.co/nokeepai/Inkling-2-Mini-Unbound-GGUF/resolve/main/Inkling-2-Mini-Unbound-v3-IQ3_M.gguf'
$size=13258938528L
$expect='7744ceb97e843007661a7195a0bc9fbea1080fd8431f72ec080b6126feaf0884'
$dst='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.intact.gguf'
$dir='D:\perf500k\staging\v3parts'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$N=6
$chunk=[math]::Floor($size/$N)
$procs=@()
for ($i=0; $i -lt $N; $i++) {
  $s=[int64]($i*$chunk); $e=[int64][math]::Min($size-1,($i+1)*$chunk-1)
  $part=Join-Path $dir "part$i"
  $args=@('-sL','--retry','5','--retry-delay','5','--retry-all-errors','--connect-timeout','30','-r',"$s-$e",'-o',$part,$url)
  $procs += Start-Process -FilePath 'curl.exe' -ArgumentList $args -NoNewWindow -PassThru
}
'parts launched: ' + $procs.Count
foreach ($p in $procs) { $p.WaitForExit() }
'--- assembling ---'
$ok=$true
for ($i=0; $i -lt $N; $i++) {
  $part=Join-Path $dir "part$i"
  $s=[int64]($i*$chunk); $e=[int64][math]::Min($size-1,($i+1)*$chunk-1)
  $want=$e-$s+1
  $have=(Get-Item $part).Length
  "part$i want=$want have=$have $(if($have -eq $want){'ok'}else{'BAD'})"
  if ($have -ne $want) { $ok=$false }
}
if (-not $ok) { 'PARTS_BAD' | Set-Content D:\perf500k\staging\v3-dl.done; exit 1 }
$out=[IO.File]::Open($dst,'Create')
for ($i=0; $i -lt $N; $i++) {
  $in=[IO.File]::OpenRead((Join-Path $dir "part$i"))
  $in.CopyTo($out, 1MB)
  $in.Close()
}
$out.Close()
"assembled bytes: $((Get-Item $dst).Length)"
$h=(Get-FileHash $dst -Algorithm SHA256).Hash
"sha256: $h"
"expect: $expect"
"MATCH $($h -eq $expect)" | Set-Content D:\perf500k\staging\v3-dl.done
Remove-Item (Join-Path $dir '*') -Force -ErrorAction SilentlyContinue
