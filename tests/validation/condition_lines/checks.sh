#!/usr/bin/env bash
set -euo pipefail
test "$(pwd -P)" = "$RUNNER_TEMP/lines-B"
log="$RUNNER_TEMP/logs"
export PYTHON="$RUNNER_TEMP/3.12.13/bin/python"
cargo fmt --all -- --check
cargo clippy --locked -p ryupy-hir -p ryupy-mir --all-targets -- -D warnings
cargo clippy --locked -p ryupy-mir --all-targets --features trace-adapter-test -- -D warnings
cargo test --locked -p ryupy-hir --lib | tee "$log/hir.log"
for arm in default trace; do
  flags=()
  if test "$arm" = trace; then flags=(--features trace-adapter-test); fi
  cargo test --locked -p ryupy-mir "${flags[@]}" --lib | tee "$log/$arm.log"
  grep -F 'trace_lowering_tests::condition_lines_follow_executed_operands_and_restore_before_truth ... ok' "$log/$arm.log"
  grep -F 'trace_lowering_tests::explicit_raise_orders_binding_before_preparation_without_trace_admission ... ok' "$log/$arm.log"
  grep -F 'trace_domain_tests::original_frames_has_closed_value_and_error_flow ... ok' "$log/$arm.log"
done
