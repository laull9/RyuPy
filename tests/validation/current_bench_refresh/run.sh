#!/usr/bin/env bash
# Own runner scratch only; do not change cgroup, use optional permitted single core; raw if old gate refuses.
set -euo pipefail
p="$GITHUB_WORKSPACE/harness/tests/validation/current_bench_refresh"
receipts="$WORKROOT/receipts"
mkdir -p "$receipts"
core="$("$CP" -c 'import os;print(min(os.sched_getaffinity(0)))')"
printf '%s\n' "$core" > "$receipts/core.txt"
cc -std=c11 -O2 -Wall -Wextra -Werror "$p/supervisor.c" -o "$WORKROOT/supervisor"
"$CP" -B "$p/prepare.py" setup
# No RyuPy marker or timing-specific changes in raw children.
unset RYUPY_FOREACH_PYTHON RYUPY_PIC RYUPY_STATS PYTHONPATH PYTHONWARNINGS LD_DEBUG LD_DEBUG_OUTPUT DOTNET_EventPipe
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONIOENCODING=utf-8
snapshot() {
  if ! taskset -c "$core" "$CP" -B "$p/host.py" "$core" "$1" "$2"; then
    touch "$receipts/global_host_hold"
  fi
}
calibrate() {
  local side="$1" f="$receipts/calibration-${1}.raw"
  : > "$f"
  local n k
  for n in 0 16 64 128; do
    for k in 1 2 3; do taskset -c "$core" "$WORKROOT/supervisor" parent 0 "$n" >> "$f" || true; done
  done
  for n in 0 16; do
    for k in 1 2 3; do taskset -c "$core" "$WORKROOT/supervisor" parent 96 "$n" >> "$f" || true; done
  done
  "$CP" -B "$p/calibration.py" "$f" "$receipts/calibration-$side.json" || true
}
calibrate pre
snapshot "$receipts/initial-host.jsonl" initial-a
sleep .25
snapshot "$receipts/initial-host.jsonl" initial-b
while IFS= read -r name; do
  [[ -n "$name" ]] || continue
  if ! "$CP" -B "$p/prepare.py" "$name"; then
    mkdir -p "$receipts/$name"; printf 'prepare failed\n' > "$receipts/$name/prepare-failure"
  fi
  case_root="$WORKROOT/case"; f="$receipts/$name"
  if [[ -f "$case_root/schedule.tsv" ]]; then
    : > "$f/raw.tsv"
    snapshot "$f/host.jsonl" initial-a
    sleep .25
    snapshot "$f/host.jsonl" initial-b
    start="$SECONDS"; prev=""
    while IFS=$'\t' read -r block label cmd arg arg2 extra; do
      [[ -n "$cmd" ]] || continue
      [[ -z "${extra:-}" ]] || { printf 'unexpected argv\n' > "$f/raw-error"; break; }
      if [[ -n "$prev" && "$prev" != "$block" ]]; then snapshot "$f/host.jsonl" "block-$prev"; fi
      prev="$block"
      # Fixed per-case observational ceiling, no retry, no sample removal.
      if (( SECONDS - start > 1500 )); then printf 'case ceiling\n' > "$f/raw-error"; break; fi
      stem="$case_root/sample-$block-$label"
      args=("$cmd")
      if [[ -n "${arg:-}" ]]; then args+=("$arg"); fi
      if [[ -n "${arg2:-}" ]]; then args+=("$arg2"); fi
      rc=0
      taskset -c "$core" "$WORKROOT/supervisor" run "$case_root/cwd" "$stem.stdout" "$stem.stderr" "${args[@]}" > "$stem.json" 2> "$stem.supervisor.stderr" || rc=$?
      line="$(cat "$stem.json")"
      [[ -n "$line" ]] || line='{}'
      printf '%s\t%s\t%s\t%s\n' "$block" "$label" "$rc" "$line" >> "$f/raw.tsv"
      if [[ "$rc" != 0 ]]; then cat "$stem.supervisor.stderr" >> "$f/supervisor-errors"; fi
    done < "$case_root/schedule.tsv"
    if [[ -n "$prev" ]]; then snapshot "$f/host.jsonl" "block-$prev"; fi
  fi
  "$CP" -B "$p/summarize.py" "$name" || printf 'summarize failed\n' > "$f/summarize-failure"
  # Only this unique scratch case (already saved build, oracle, physical receipt & raw observations).
  rm -rf -- "$case_root"
done < "$WORKROOT/cases.txt"
calibrate post
"$CP" -B "$p/summarize.py" final
