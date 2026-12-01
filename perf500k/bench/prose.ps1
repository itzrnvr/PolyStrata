$ProgressPreference='SilentlyContinue'
foreach ($f in @('prose1m.txt','prose600k.txt','prose400k.txt','prose300k.txt','prose250k.txt')) {
  $p = "D:\PolyStrata-deploy\bench\$f"
  if (Test-Path $p) {
    $raw = Get-Content $p -Raw
    $n = ($raw.Trim() -split ',').Count
    $head = $raw.Trim().Substring(0, [Math]::Min(60, $raw.Trim().Length))
    "$f  ids=$n  head=[$head]"
  }
}
'--- v2.1 IQ3_M final file? ---'
Get-ChildItem D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M* | Select-Object Name,@{n='GB';e={[math]::Round($_.Length/1GB,3)}},LastWriteTime | Format-Table -AutoSize
if (Test-Path D:\perf500k\staging\gguf-download.done) { 'download done: ' + (Get-Content D:\perf500k\staging\gguf-download.done) }
