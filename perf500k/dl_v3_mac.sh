#!/bin/zsh
# Download the publisher's v2.1-style v3 IQ3_M (same name/size/arch as the local copy, but the runnable build).
URL="https://huggingface.co/nokeepai/Inkling-2-Mini-Unbound-GGUF/resolve/main/Inkling-2-Mini-Unbound-v3-IQ3_M.gguf"
OUT=/tmp/poly-500k.fXqcjm/perf500k/v3pub.gguf
DIR=/tmp/poly-500k.fXqcjm/perf500k/v3parts
SIZE=13258938528
EXPECT=7744ceb97e843007661a7195a0bc9fbea1080fd8431f72ec080b6126feaf0884
N=6
mkdir -p "$DIR"
chunk=$(( (SIZE + N - 1) / N ))
for ((i=0;i<N;i++)); do
  s=$(( i*chunk )); e=$(( s+chunk-1 )); (( e > SIZE-1 )) && e=$(( SIZE-1 ))
  ( curl -sL --retry 8 --retry-delay 5 --retry-all-errors --connect-timeout 30 -r "$s-$e" -o "$DIR/part$i" "$URL" ) &
done
wait
ok=1
for ((i=0;i<N;i++)); do
  s=$(( i*chunk )); e=$(( s+chunk-1 )); (( e > SIZE-1 )) && e=$(( SIZE-1 ))
  want=$(( e-s+1 )); have=$(stat -f%z "$DIR/part$i" 2>/dev/null || echo 0)
  echo "part$i want=$want have=$have"
  (( have == want )) || ok=0
done
(( ok == 1 )) || { echo "PARTS_BAD"; exit 1; }
cat "$DIR"/part0 "$DIR"/part1 "$DIR"/part2 "$DIR"/part3 "$DIR"/part4 "$DIR"/part5 > "$OUT"
echo "assembled: $(stat -f%z "$OUT") bytes"
h=$(shasum -a 256 "$OUT" | cut -d' ' -f1)
echo "sha256: $h"
echo "expect: $EXPECT"
if [[ "$h" == "$EXPECT" ]]; then echo "DOWNLOAD_VERIFIED"; else echo "HASH_MISMATCH"; fi
