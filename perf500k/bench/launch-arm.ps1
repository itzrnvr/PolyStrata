param(
  [Parameter(Mandatory=$true)][string]$Tag,
  [Parameter(Mandatory=$true)][string]$Tokens,
  [int]$MaxNew = 512,
  [string]$Profile = '',
  [int]$TimeoutMin = 25
)
$ProgressPreference='SilentlyContinue'
$exe = 'D:\PolyStrata-500k\engine\build-500k\strata-poly.exe'
$model = 'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf'
$outDir = 'D:\perf500k\runs'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
Remove-Item (Join-Path $outDir "$Tag.json") -Force -ErrorAction SilentlyContinue
$ps = "& 'D:\perf500k\run-arm.ps1' -Exe '$exe' -Model '$model' -Tokens '$Tokens' -MaxNew $MaxNew -Tag '$Tag' -TimeoutMin $TimeoutMin -Profile '$Profile'"
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = "powershell.exe -NoProfile -ExecutionPolicy Bypass -Command `"$ps`""; CurrentDirectory = 'D:\perf500k' }
"launched $Tag pid=$($r.ProcessId) ret=$($r.ReturnValue) tokens=$Tokens maxnew=$MaxNew profile=$Profile"
