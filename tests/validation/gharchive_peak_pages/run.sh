#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; if ((rc)); then echo "PEAK_PAGE_DIAGNOSTIC_REFUSED status=$rc"; fi' EXIT
harness="$(cd "$(dirname "$0")" && pwd)"
source "$WORKROOT/rss-plan.sh"
root="$WORKROOT/peak-page-supervisor";mkdir -p "$root" "$RSS_TOP/diagnostic-outputs"
cc -O2 -Wall -Wextra -Werror "$harness/supervisor.c" -o "$root/supervisor"
supervisor="$root/supervisor"
core="$("$CP_EXEC" -IS -c 'import os;print(min(os.sched_getaffinity(0)))')"
calibrate() {
    local phase="$1"
    local raw="$RSS_RECEIPTS/calibration-$phase-raw.jsonl"
    for rep in 1 2 3; do
        for dose in 0 16 64 128; do taskset -c "$core" "$supervisor" parent 0 "$dose" >> "$raw"; done
        for dose in 0 16; do taskset -c "$core" "$supervisor" parent 96 "$dose" >> "$raw"; done
    done
    "$CP_EXEC" -B "$harness/calibration.py" "$raw" "$RSS_RECEIPTS/calibration-$phase.json"
}
calibrate pre
"$CP_EXEC" -B "$harness/memory_context.py" > "$RSS_RECEIPTS/memory-before.json"
for index in 0 1 2 3 4 5; do
    order=(C R R C C R)
    label=${order[$index]}
    out="$RSS_TOP/diagnostic-outputs/$index-$label.out"
    err="$RSS_TOP/diagnostic-outputs/$index-$label.err"
    raw="$RSS_RECEIPTS/$index-$label-final.json"
    samples="$RSS_RECEIPTS/$index-$label-samples.jsonl"
    if [[ "$label" = C ]]; then
        cmd=("$CP_EXEC" -SB "$CP_ENTRY");extra=("PYTHONPATH=$CP_PATH")
    else
        cmd=("$AOT_EXEC");extra=("PYTHONHOME=/absent" "DOTNET_ROOT=/absent" "RYUPY_STATS=$RSS_RECEIPTS/$index-$label-stats.json")
    fi
    rc=0
    taskset -c "$core" /usr/bin/env -i "PATH=" "HOME=$CLEAN_HOME" "TMPDIR=$CLEAN_TMP" "TEMP=$CLEAN_TMP" "TMP=$CLEAN_TMP" LC_ALL=C.UTF-8 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 PYTHON_COLORS=0 "${extra[@]}" "$supervisor" sample "$DATA_DIR" "$out" "$err" "$samples" "${cmd[@]}" > "$raw" || rc=$?
    if ((rc != 0)); then echo "PEAK_PAGE_DIAGNOSTIC_REFUSED own-child sample status=$rc index=$index";exit 75;fi
    if [[ -s "$err" ]] || ! cmp -s "$out" "$ORACLE"; then echo "PEAK_PAGE_DIAGNOSTIC_REFUSED actual output mismatch $index";exit 75;fi
    printf '%s\t%s\t%s\t%s\n' "$index" "$label" "$(sha256sum "$out" | cut -d' ' -f1)" "$(wc -c < "$out")" >> "$RSS_RECEIPTS/diagnostic-output-checks.tsv"
done
"$CP_EXEC" -B "$harness/memory_context.py" > "$RSS_RECEIPTS/memory-after.json"
calibrate post
"$CP_EXEC" -B "$harness/analyze.py" "$RSS_RECEIPTS" "$DATA_DIR" "$ORACLE"
