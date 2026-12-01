param(
  [Parameter(Mandatory=$true)][string]$Exe,
  [Parameter(Mandatory=$true)][string]$Model,
  [Parameter(Mandatory=$true)][string]$Tokens,
  [Parameter(Mandatory=$true)][int]$MaxNew,
  [Parameter(Mandatory=$true)][string]$Tag,
  [string]$Profile = '',            # --expert-profile: the frozen, zero-swap arm
  [string]$Trace = '',              # STRATA_ROUTE_TRACE: the decode-only route trace file
  [switch]$NoGraphs,                # --no-graphs: every token routes through the traced path
  [int]$ZhaTime = 0,                # STRATA_ZHA_TIME: sample the ZHA stages every Nth decode token
  [switch]$NoZha,                  # no ZHA index: the ordinary attention path
  [int]$TimeoutMin = 40,
  [string]$OutDir = 'D:\perf500k\runs'
)
$ProgressPreference = 'SilentlyContinue'
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$log = Join-Path $OutDir "$Tag.log"
$res = Join-Path $OutDir "$Tag.json"

# the shipped deployment's settings: ZHA, q8_0 KV, q5_0 attention weights, bf16 loop controllers,
# tail-skip 5, 11 CPU threads, the 512K cap.
if (-not $NoZha) { $env:STRATA_INK_ZHA = 'D:\PolyStrata-deploy\zha\inkling-2-mini-refs-c64-r4.bin' } else { Remove-Item Env:\STRATA_INK_ZHA -ErrorAction SilentlyContinue }
$env:STRATA_DECODE_STATS = '1'          # the decode-only diagnostics of patch 1
$env:STRATA_PROFILE_SAVE = (Join-Path $OutDir "$Tag.profile.txt")
if ($Trace -ne '') { $env:STRATA_ROUTE_TRACE = $Trace } else { Remove-Item Env:\STRATA_ROUTE_TRACE -ErrorAction SilentlyContinue }

$args = @('--model', $Model, '--tokens', "@$Tokens", '--max-new', "$MaxNew",
          '--max-context', '524288', '--kv', 'q8_0', '--attn-requant', 'q5_0', '--loop-bf16',
          '--tail-skip', '5', '--ram-experts-mib', '-1', '--threads', '11', '--lookup', '0')
if ($Profile -ne '') { $args += @('--expert-profile', $Profile) }
if ($NoGraphs) { $args += '--no-graphs' }
if ($ZhaTime -gt 0) { $env:STRATA_ZHA_TIME = "$ZhaTime" } else { Remove-Item Env:\STRATA_ZHA_TIME -ErrorAction SilentlyContinue }

function Snap($label) {
  $os = Get-CimInstance Win32_OperatingSystem
  $gpu = & nvidia-smi --query-gpu=memory.used,memory.free,clocks.sm,temperature.gpu,utilization.gpu --format=csv,noheader
  [pscustomobject]@{ label = $label; free_ram_mib = [math]::Round($os.FreePhysicalMemory/1KB,0)
                      total_ram_mib = [math]::Round($os.TotalVisibleMemorySize/1KB,0)
                      gpu = $gpu; t = (Get-Date).ToString('o') }
}

$before = Snap 'before'
$sw = [Diagnostics.Stopwatch]::StartNew()
$p = Start-Process -FilePath $Exe -ArgumentList $args -NoNewWindow -PassThru `
      -RedirectStandardOutput "$OutDir\$Tag.out" -RedirectStandardError $log
$done = $p.WaitForExit($TimeoutMin * 60 * 1000)
if (-not $done) { $p.Kill(); $sw.Stop(); "TIMEOUT after $TimeoutMin min" | Tee-Object -FilePath $log -Append }
$sw.Stop()
$after = Snap 'after'

$eng = Get-Content $log -ErrorAction SilentlyContinue | Select-String -Pattern '^prompt .*generated .*tok/s' | Select-Object -Last 1
$dec = Get-Content $log -ErrorAction SilentlyContinue | Select-String -Pattern '^decode-stats ' | Select-Object -Last 1
$obj = [ordered]@{
  tag = $Tag; exit = $(if ($done) { $p.ExitCode } else { 'timeout' })
  wall_s = [math]::Round($sw.Elapsed.TotalSeconds,1); max_new = $MaxNew
  tokens_file = $Tokens; model = $Model; profile = $Profile
  before = $before; after = $after
  engine_summary = $(if ($eng) { $eng.Line } else { '' })
  decode_stats = $(if ($dec) { $dec.Line } else { '' })
}
($obj | ConvertTo-Json -Depth 6) | Set-Content -Path $res -Encoding UTF8
"DONE $Tag wall_s=$($obj.wall_s)"
if ($obj.decode_stats) { $obj.decode_stats }
