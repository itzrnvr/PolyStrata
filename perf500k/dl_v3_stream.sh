#!/bin/zsh
# Stream the publisher's v3 IQ3_M straight to winpc: nothing large on this disk, and it resumes.
URL="https://huggingface.co/nokeepai/Inkling-2-Mini-Unbound-GGUF/resolve/main/Inkling-2-Mini-Unbound-v3-IQ3_M.gguf"
SIZE=13258938528
EXPECT=7744ceb97e843007661a7195a0bc9fbea1080fd8431f72ec080b6126feaf0884
N=4
chunk=$(( (SIZE + N - 1) / N ))
remote_size() { ssh -o BatchMode=yes winpc "powershell -NoProfile -Command \"if (Test-Path D:\\perf500k\\v3parts\\part$1) { (Get-Item D:\\perf500k\\v3parts\\part$1).Length } else { 0 }\"" 2>/dev/null | tr -d '\r' | tail -1; }
stream_part() {
  local i=$1
  local s=$(( i*chunk )) e=$(( s+chunk-1 )); (( e > SIZE-1 )) && e=$(( SIZE-1 ))
  local want=$(( e-s+1 ))
  for attempt in {1..500}; do
    local have=$(remote_size $i); [[ -z $have ]] && have=0
    (( have >= want )) && { echo "part$i complete"; return 0; }
    local rs=$(( s+have ))
    echo "$(date +%H:%M:%S) part$i attempt$attempt have=$have want=$want"
    curl -sL --connect-timeout 30 --max-time 1800 --retry 2 --retry-delay 5 -r "$rs-$e" "$URL" \
      | ssh -o BatchMode=yes winpc "powershell -NoProfile -Command \"\$i=[Console]::OpenStandardInput(); \$o=New-Object IO.FileStream('D:\\perf500k\\v3parts\\part$i',[IO.FileMode]::Append); \$i.CopyTo(\$o,1MB); \$o.Close()\"" 2>/dev/null
    sleep 3
  done
  return 1
}
for ((i=0;i<N;i++)); do stream_part $i & done
wait
echo '--- assembling on the host ---'
ssh -o BatchMode=yes winpc "powershell -NoProfile -Command \"\$out=[IO.File]::Create('D:\\models\\inkling-unbound\\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf.intact'); for (\$i=0;\$i -lt $N;\$i++){ \$in=[IO.File]::OpenRead('D:\\perf500k\\v3parts\\part'+\$i); \$in.CopyTo(\$out,1MB); \$in.Close() }; \$out.Close(); (Get-FileHash 'D:\\models\\inkling-unbound\\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf.intact' -Algorithm SHA256).Hash\"" 2>/dev/null | tail -2
echo "expect: $EXPECT"
