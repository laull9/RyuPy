#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; if ((rc)); then echo "RSS_NO_SCORE run refused status=$rc"; fi' EXIT
harness="$(cd "$(dirname "$0")" && pwd)"
source "$WORKROOT/rss-plan.sh"
root="$WORKROOT/rss-native-supervisor"
mkdir -p "$root" "$RSS_TOP/raw-outputs"
cc -O2 -Wall -Wextra -Werror "$harness/supervisor.c" -o "$root/supervisor"
supervisor="$root/supervisor"
core="$("$CP_EXEC" -IS -c 'import os;print(min(os.sched_getaffinity(0)))')"
printf '%s\n' "$core" > "$RSS_RECEIPTS/rss-core.txt"
calibrate() {
    local phase="$1"
    local raw="$RSS_RECEIPTS/calibration-$phase-raw.jsonl"
    for rep in 1 2 3; do
        for dose in 0 16 64 128; do taskset -c "$core" "$supervisor" parent 0 "$dose" >> "$raw"; done
        for dose in 0 16; do taskset -c "$core" "$supervisor" parent 96 "$dose" >> "$raw"; done
    done
    "$CP_EXEC" -B "$harness/calibration.py" "$raw" "$RSS_RECEIPTS/calibration-$phase.json"
}
host_point() { taskset -c "$core" "$CP_EXEC" -B "$harness/host.py" "$core" "$1" "$RSS_RECEIPTS/rss-host-snapshots.jsonl"; }
calibrate pre
minimum=$("$CP_EXEC" -IS -c 'import json,sys; print(max(32768,8*int(json.load(open(sys.argv[1]))["observed_low_empty_floor_kib"])))' "$RSS_RECEIPTS/calibration-pre.json")
host_point initial-a
sleep .25
host_point initial-b
orders=(CRrc RcCr crRC rCcR)
for block in $(seq 0 11); do
    order=${orders[$((block%4))]}
    printf '%s\t%s\n' "$block" "$order" >> "$RSS_RECEIPTS/rss-schedule.tsv"
    for ((j=0;j<4;j++)); do
        label=${order:j:1}
        out="$RSS_TOP/raw-outputs/b$block-$label.out"
        err="$RSS_TOP/raw-outputs/b$block-$label.err"
        raw="$RSS_TOP/raw-outputs/b$block-$label.json"
        if [[ "$label" = C || "$label" = c ]]; then
            cmd=("$CP_EXEC" -SB "$CP_ENTRY")
            extra=("PYTHONPATH=$CP_PATH")
        else
            cmd=("$AOT_EXEC")
            extra=("PYTHONHOME=/absent" "DOTNET_ROOT=/absent")
        fi
        rc=0
        taskset -c "$core" /usr/bin/env -i "PATH=" "HOME=$CLEAN_HOME" "TMPDIR=$CLEAN_TMP" "TEMP=$CLEAN_TMP" "TMP=$CLEAN_TMP" LC_ALL=C.UTF-8 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 PYTHON_COLORS=0 "${extra[@]}" "$supervisor" run "$DATA_DIR" "$out" "$err" "${cmd[@]}" > "$raw" || rc=$?
        printf '%s\t%s\t' "$block" "$label" >> "$RSS_RECEIPTS/rss-raw.jsonl"
        if [[ -s "$raw" ]]; then cat "$raw" >> "$RSS_RECEIPTS/rss-raw.jsonl"; else printf '{"no_measurement":true,"status":%d}\n' "$rc" >> "$RSS_RECEIPTS/rss-raw.jsonl"; fi
        if ((rc != 0)); then echo "RSS_NO_SCORE native supervisor invalid exit $rc $block $label";exit 75;fi
        if ! "$CP_EXEC" -IS -c 'import json,sys; r=json.load(open(sys.argv[1])); assert r["hwm_kib"]>=int(sys.argv[2])' "$raw" "$minimum"; then echo "RSS_NO_SCORE app HWM not far above measured floor $block $label";exit 75;fi
        if [[ -s "$err" ]] || ! cmp -s "$out" "$ORACLE"; then echo "RSS_NO_SCORE actual output mismatch $block $label";exit 75;fi
        printf '%s\t%s\t%s\t%s\n' "$block" "$label" "$(sha256sum "$out" | cut -d' ' -f1)" "$(wc -c < "$out")" >> "$RSS_RECEIPTS/rss-output-checks.tsv"
    done
    host_point "block-$block"
done
host_point final-before-calibration
calibrate post
host_point final-after-calibration
"$CP_EXEC" -B "$harness/score.py" "$RSS_RECEIPTS" "$DATA_DIR" "$ORACLE"
