$ProgressPreference='SilentlyContinue'
'--- cancel the MXFP4 download ---'
Get-CimInstance Win32_Process -Filter "Name='curl.exe'" | Where-Object { $_.CommandLine -match 'MXFP4' } | ForEach-Object { "killing curl pid=$($_.ProcessId)"; Stop-Process -Id $_.ProcessId -Force }
Get-CimInstance Win32_Process -Filter "Name='cmd.exe'" | Where-Object { $_.CommandLine -match 'stage-mxfp4' } | ForEach-Object { "killing launcher pid=$($_.ProcessId)"; Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Seconds 2
Remove-Item D:\models\inkling-unbound\Inkling-2-Mini-MXFP4_MOE.gguf.partial -Force -ErrorAction SilentlyContinue
Remove-Item D:\perf500k\staging\mxfp4-download.done -Force -ErrorAction SilentlyContinue
'partial removed: ' + (-not (Test-Path D:\models\inkling-unbound\Inkling-2-Mini-MXFP4_MOE.gguf.partial))
'--- the v3 checkpoint ---'
Get-ChildItem D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf | Select-Object Name,@{n='GB';e={[math]::Round($_.Length/1GB,3)}},LastWriteTime | Format-Table -AutoSize
'--- v3 tokenizer metadata ---'
& C:\Python313\python.exe -c "import sys,json,hashlib; sys.path.insert(0,r'D:\perf500k\tools'); from gguf_reader import GGUFFile; import pathlib; g=GGUFFile(pathlib.Path(r'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf')); md=g.metadata; t=md.get('tokenizer.ggml.tokens'); m=md.get('tokenizer.ggml.merges'); print('vocab',len(t) if t else None,'merges',len(m) if m else None,'pre',md.get('tokenizer.ggml.pre')); print('tokens_sha256', hashlib.sha256(json.dumps(t,ensure_ascii=False).encode()).hexdigest() if t else None)"
