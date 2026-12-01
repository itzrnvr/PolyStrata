#!/bin/zsh
# usage: psrun.sh script.ps1  — runs a local .ps1 on winpc via EncodedCommand (or -File for big scripts)
set -e
enc=$(python3 -c 'import sys,base64;print(base64.b64encode(open(sys.argv[1],"rb").read().decode("utf-8").encode("utf-16le")).decode())' "$1")
if [ ${#enc} -lt 6000 ]; then
  ssh -T -o BatchMode=yes winpc powershell -NoProfile -NonInteractive -EncodedCommand "$enc" 2>/dev/null
else
  base=$(basename "$1")
  ssh -o BatchMode=yes winpc "if not exist D:\\perf500k mkdir D:\\perf500k" 2>/dev/null
  scp -q -o BatchMode=yes "$1" winpc:D:/perf500k/"$base" 2>/dev/null
  ssh -T -o BatchMode=yes winpc powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "D:\\perf500k\\$base" 2>/dev/null
fi
