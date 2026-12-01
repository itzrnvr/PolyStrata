$ProgressPreference='SilentlyContinue'
$f='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf'
$size=(Get-Item $f).Length
$n=[int64](64*1024*1024)
$off=$size-$n
$fs=[IO.File]::OpenRead($f); $fs.Seek($off,'Begin')|Out-Null
$out=[IO.File]::Create('D:\perf500k\staging\v3tail-local.bin')
$fs.CopyTo($out,1MB); $out.Close(); $fs.Close()
"tail offset=$off size=$n"
'--- the parallel download parts (fallback) ---'
Get-ChildItem D:\perf500k\staging\v3parts -ErrorAction SilentlyContinue | Select-Object Name,@{n='MB';e={[math]::Round($_.Length/1MB,1)}} | Format-Table -AutoSize
