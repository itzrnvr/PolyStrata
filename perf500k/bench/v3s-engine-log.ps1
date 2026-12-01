param([string]$Tag = 'fx2-nsys')
$ProgressPreference='SilentlyContinue'
$w = 'D:\perf500k-v3\runs'
foreach ($f in "$Tag.log", "$Tag.out") {
  if (Test-Path "$w\$f") {
    $t = [IO.File]::ReadAllText("$w\$f")
    $ls = @($t -split "`n" | Where-Object { $_.Trim() })
    "=== $f : $($ls.Count) lines ==="
    $ls | Select-Object -First 14 | ForEach-Object { '  ' + $_.Substring(0, [Math]::Min(240, $_.Length)) }
  } else { "=== $f : not present ===" }
}
Get-ChildItem $w -Filter "$Tag*" | ForEach-Object { "$($_.Name) $($_.Length)" }
