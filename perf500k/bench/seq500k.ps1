$ProgressPreference='SilentlyContinue'
$exe='D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$model='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf'
$tokens='D:\perf500k\smoke\ids500k.txt'
$prof='D:\perf500k\profiles\expert-profile-frozen.txt'
Remove-Item D:\perf500k\runs\seq500k.done -Force -ErrorAction SilentlyContinue
if (-not (Test-Path $tokens)) {
  'building the 500k prompt'
  $py = $null
  foreach ($c in @('D:\PolyStrata\terminal\.venv\Scripts\python.exe','C:\Python313\python.exe')) {
    if (Test-Path $c) { $r = & $c -c "import tokenizers; print(tokenizers.__version__)" 2>&1; if ($LASTEXITCODE -eq 0) { $py = $c; break } }
  }
  "tokenizer python: $py"
  & $py 'D:\perf500k\build500k.py' *>> D:\perf500k\runs\build500k.log
}
if (-not (Test-Path $tokens)) { 'PROMPT_BUILD_FAILED' | Set-Content D:\perf500k\runs\seq500k.done; exit 1 }
"prompt ids: $((Get-Content $tokens -Raw).Split(',').Count)"
& 'D:\perf500k\run-arm.ps1' -Exe $exe -Model $model -Tokens $tokens -MaxNew 2048 -Tag 'ladder500k-frozen' -TimeoutMin 30 -Profile $prof
'ALL DONE' | Set-Content D:\perf500k\runs\seq500k.done
