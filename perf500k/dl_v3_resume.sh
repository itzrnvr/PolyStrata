#!/bin/zsh
# Resumable parallel range download of the publisher's v3 IQ3_M (the local copy is a non-published build
# that faults in the engine; this is the same checkpoint+quant from the repo).
URL="https://huggingface.co/nokeepai/Inkling-2-Mini-Unbound-GGUF/resolve/main/Inkling-2-Mini-Unbound-v3-IQ3_M.gguf"
OUT=/tmp/poly-500k.fXqcjm/perf500k/v3pub.gguf
DIR=/tmp/poly-500k.fXqcjm/perf500k/v3parts
SIZE=13258938528
EXPECT=7744ceb97e843007661a7195a0bc9fbea1080fd8431f72ec080b6126feaf0884
N=6
mkdir -p "$DIR"
chunk=$(( (SIZE + N - 1) / N ))
fetch_part() {
  local i=$1
  local s=$(( i*chunk )) e=$(( s+chunk-1 )); (( e > SIZE-1 )) && e=$(( SIZE-1 ))
  local want=$(( e-s+1 )) part="$DIR/part$i"
  for attempt in {1..200}; do
    local have=0
    [[ -f $part ]] && have=$(stat -f%z "$part")
    (( have >= want )) && return 0
    local rs=$(( s+have ))
    echo "$(date +%H:%M:%S) part$i attempt$attempt range $rs-$e have=$have want=$want"
    curl -sL --connect-timeout 30 --max-time 900 --retry 3 --retry-delay 5 -r "$rs-$e" -o "$DIR/rest$i" "$URL"
    local got=$(stat -f%z "$DIR/rest$i" 2>/dev/null || echo 0)
    echo "$(date +%H:%M:%S) part$i got=$got"
    if (( got > 0 )); then cat "$DIR/rest$i" >> "$part"; fi
    sleep 2
  done
  return 1
}
for ((i=0;i<N;i++)); do fetch_part $i & done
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
echo "sha256: $h"; echo "expect: $EXPECT"
[[ "$h" == "$EXPECT" ]] && echo DOWNLOAD_VERIFIED || echo HASH_MISMATCH
