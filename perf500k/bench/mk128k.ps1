$ProgressPreference='SilentlyContinue'
$raw = Get-Content D:\PolyStrata\terminal\ids250k-diverse.txt -Raw
$ids = $raw.Trim() -split ','
Set-Content -Path D:\perf500k\smoke\ids128k.txt -Value ($ids[0..131071] -join ',') -NoNewline -Encoding ASCII
"ids128k count: $((Get-Content D:\perf500k\smoke\ids128k.txt -Raw).Split(',').Count)"
