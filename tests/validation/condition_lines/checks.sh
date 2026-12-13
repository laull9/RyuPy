#!/usr/bin/env bash
set -euo pipefail
test "$(pwd -P)" = "$RUNNER_TEMP/lines-B"
log="$RUNNER_TEMP/logs"
export PYTHON="$RUNNER_TEMP/3.12.13/bin/python"
cargo fmt --all -- --check
cargo clippy --locked -p ryupy-hir -p ryupy-mir --all-targets -- -D warnings
cargo clippy --locked -p ryupy-mir --all-targets --features trace-adapter-test -- -D warnings
cargo test --locked -p ryupy-hir --lib | tee "$log/hir.log"
cargo test --locked -p ryupy-mir --lib | tee "$log/default.log"
core=(
  trace_lowering_tests::condition_lines_follow_executed_operands_and_restore_before_truth
  trace_lowering_tests::explicit_raise_orders_binding_before_preparation_without_trace_admission
  trace_domain_tests::original_frames_has_closed_value_and_error_flow
)
focused=(
  "${core[@]}"
  trace_adapter_test_tests::trace_adapter_abi_rejects_wrong_arguments_results_and_array_calls
  trace_adapter_test_tests::trace_adapter_admission_rejects_unimplemented_semantics
  trace_adapter_test_tests::trace_adapter_native_typed_cfg_keeps_real_call_and_handle_before_pop
  trace_adapter_test_tests::trace_adapter_real_typed_cfg_receives_before_pop_with_exact_caught_local
)
for name in "${core[@]}"; do grep -Fx "test $name ... ok" "$log/default.log"; done
cargo test --locked -p ryupy-mir --lib --features trace-adapter-test -- --exact "${focused[@]}" | tee "$log/trace.log"
for name in "${focused[@]}"; do grep -Fx "test $name ... ok" "$log/trace.log"; done
grep -F 'test result: ok. 7 passed; 0 failed; 0 ignored;' "$log/trace.log"

# 独立证据，不作为上面任一生产或特性测试的替代。S2a 拒绝非探针构造；
# 复核完整特性套件与冻结 A 的差异，不能把新增失败算成已知拒绝。
git worktree add --detach "$RUNNER_TEMP/lines-A" "$BASE"
for arm in A B; do
  (
    cd "$RUNNER_TEMP/lines-$arm"
    test "$(git rev-parse HEAD)" = "$BASE"
    test "$(git rev-parse HEAD^{tree})" = "$TREE"
    status=0
    cargo test --locked -p ryupy-mir --lib --features trace-adapter-test > "$log/$arm-full-feature.log" || status=$?
    test "$status" = 101
    if test "$arm" = A; then test -z "$(git status --porcelain)"; fi
  )
done
"$PYTHON" -IBS - "$log" <<'PY'
import hashlib
from pathlib import Path
import re
import sys

def normalized(s):
    rows = re.findall(r'^test (\S+) \.\.\. (ok|FAILED|ignored)\b', s, re.M)
    failures = re.findall(r'^---- (\S+) stdout ----\n(.*?)(?=\n---- |\nfailures:)', s, re.S | re.M)
    assert len(dict(rows)) == len(rows) and len(dict(failures)) == len(failures) == 144
    assert set(dict(failures)) == {n for n, status in rows if status == 'FAILED'}
    result = {}
    for key, value in failures:
        value, count = re.subn(r"(?m)^thread '([^']+)' \(\d+\) panicked at ", r"thread '\1' panicked at ", value)
        assert count == 1
        result[key] = value.replace('note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace\n', '').strip()
    return dict(rows), result

log = Path(sys.argv[1])
a, before = normalized((log / 'A-full-feature.log').read_text())
b, after = normalized((log / 'B-full-feature.log').read_text())
new = 'trace_lowering_tests::condition_lines_follow_executed_operands_and_restore_before_truth'
assert new not in a and b == {**a, new: 'ok'}
assert before == after
default = (log / 'default.log').read_text().splitlines()
assert all(f'test {name} ... ok' in default for name in after)
# 原始特性日志 16655041824；只移除线程编号和一次性的 backtrace 提示。
digest = hashlib.sha256(repr(sorted(after.items())).encode()).hexdigest()
assert digest == '9ace31188ffc5529adc234bcdc55ae41a0a44d42b456c284ff20710dc3723217', digest
print('非生产特性完整差分：新增一项通过，144 项原有失败及原因一致，均已在生产套件通过', digest)
PY
