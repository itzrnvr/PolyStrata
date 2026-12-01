$ProgressPreference='SilentlyContinue'
$p='D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf.partial'
$a = (Get-Item $p).Length; $t0 = Get-Date
Start-Sleep -Seconds 60
$b = (Get-Item $p).Length
$mbps = [math]::Round((($b - $a)/1MB) / ((Get-Date) - $t0).TotalSeconds, 2)
"growth in 60s: $([math]::Round(($b-$a)/1MB,1)) MB -> $mbps MB/s ; now $([math]::Round($b/1GB,2)) GB"
"remaining: $([math]::Round((13258938528-$b)/1MB,0)) MB -> est $([math]::Round((13258938528-$b)/1MB/($mbps*60),1)) min at this rate"
