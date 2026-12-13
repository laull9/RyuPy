#!/usr/bin/env bash
# Only the temporary exported tree gets an integration target. No CLI or .NET build.
set -euo pipefail
cp312=$1
e="$RUNNER_TEMP/evidence"
phase() { echo "$1" | tee "$e/stage"; }
phase overlay
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
tmp=$(mktemp -d "$RUNNER_TEMP"/contract.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
git archive --format=tar "$GITHUB_SHA" | tar -xf - -C "$tmp"
cd "$tmp"
src=.github/validation/instance_coroutine
suite=tests/aot/instance_coroutine_contract
target=instance_coroutine_contract
test ! -e "crates/ryupy-mir/tests/$target.rs"
sha256sum "$src"/{overlay.py,instance_resume.rs,gate.sh,contract.rs} > "$e/overlay-inputs"
"$cp312" -IBS "$src/overlay.py" | tee "$e/overlay.json"
mkdir -p crates/ryupy-mir/tests
mkdir "$suite"
cp "$src/contract.rs" "crates/ryupy-mir/tests/$target.rs"
cp "$src"/{main,retry,subject,keeper,check}.py "$suite/"
{
    rustc -Vv
    cargo -V
    sha256sum Cargo.lock "crates/ryupy-mir/tests/$target.rs" "$suite"/*.py tests/aot/coroutine_super/pause.py
} | tee "$e/inputs"
grep -Fx 'release: 1.99.1' "$e/inputs"
phase cp-oracle
"$cp312" -IBS "$suite/check.py" --cp "$cp312" --evidence "$e/oracle" 2>&1 | tee "$e/cp.log"
phase compile-test-only
export CARGO_TARGET_DIR="$tmp/target"
cargo test --locked -p ryupy-mir --features native-coroutines --test "$target" --no-run \
    --message-format=json-render-diagnostics > "$tmp/cargo.jsonl" 2> >(tee "$e/build.log" >&2)
phase test-discovery
bin=$(jq -ers --arg t "$target" '
    [.[] | select(.reason=="compiler-artifact" and .target.name==$t and
         .target.kind==["test"] and .profile.test==true and .executable!=null) | .executable]
    | if length==1 then .[0] else error("expected one integration test executable") end
' "$tmp/cargo.jsonl")
test -x "$bin"
sha256sum "$bin" >> "$e/inputs"
"$bin" --list | tee "$e/tests"
grep -Fx '11 tests, 0 benchmarks' "$e/tests"

# Run both controls before interpreting either mutation suite. A missing filter is not a pass.
failed=0
run_case() {
    local name=$1
    local log="$e/$name.log"
    if "$bin" --test-threads=1 --exact "$name" --nocapture > "$log" 2>&1 \
        && grep -Fq 'test result: ok. 1 passed; 0 failed;' "$log"; then
        echo "PASS $name" | tee -a "$e/results"
    else
        echo "FAIL $name" | tee -a "$e/results"
        failed=1
    fi
    cat "$log"
}
phase mir-controls
run_case factory_anchors_control
run_case remap_control
run_case delayed_generator_and_class_cell_control
if ((failed)); then
    echo "BLOCKED: negative results cannot be interpreted" | tee -a "$e/results"
    exit 1
fi
phase admission-negatives
run_case baseline_rejects_unowned_or_shadowed_factories
run_case reject_factory_mutations_before_emission
run_case reject_linked_cross_module_resume_swap
run_case reject_lost_stolen_and_swapped_roles
run_case reject_wrong_or_unused_wrapper_and_generator_upgrade
run_case instance_async_generators_remain_rejected
run_case reject_linked_alternate_callers_and_double_erasure
run_case reject_linked_slot_rewrites_and_header_drift
test "$failed" = 0
phase passed-test-only
