param([string]$Owner = 'lane-perf500k')
$ProgressPreference = 'SilentlyContinue'
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action release -Owner $Owner
& D:\PolyStrata\gpu\gpu-lock.ps1 -Action status
