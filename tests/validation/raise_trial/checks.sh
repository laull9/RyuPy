#!/usr/bin/env bash
# 只处理临时树。真实 MIR 集成测试及 C# 白盒测试不加入原生产编译列表。
set -euo pipefail
d=$(dirname "$(realpath "$0")")
t="$RUNNER_TEMP"
test "$(pwd -P)" = "$t/raise-B"
log="$t/logs"
export PYTHON="$t/3.12.13/bin/python"
test "$("$PYTHON" -V)" = "Python 3.12.13"
dest=crates/ryupy-mir/tests/raise_contract.rs
test ! -e "$dest"
mkdir -p "$(dirname "$dest")"
cp "$d/raise_contract.rs" "$dest"
# 临时集成测试单独排版；不得格式化或重写待审产品。
rustfmt --edition 2024 "$dest"
sha256sum "$d/raise_contract.rs" "$dest" | tee "$log/injected.sha256"
cargo fmt --all -- --check
cargo clippy --locked -p ryupy-mir --all-targets -- -D warnings
cargo clippy --locked -p ryupy-mir --all-targets --features trace-adapter-test -- -D warnings
cargo test --locked -p ryupy-mir --lib | tee "$log/mir.log"
grep -F 'trace_domain_tests::original_frames_has_closed_value_and_error_flow ... ok' "$log/mir.log"
for arm in default trace; do
  flags=()
  if test "$arm" = trace; then flags=(--features trace-adapter-test); fi
  cargo test --locked -p ryupy-mir "${flags[@]}" --test raise_contract -- --nocapture | tee "$log/$arm.log"
  grep -F 'explicit_raise_source_abi_and_span ... ok' "$log/$arm.log"
done
cargo test --locked -p ryupy-mir --features trace-adapter-test --lib trace_adapter_test_tests:: | tee "$log/adapter.log"
grep -F '4 passed; 0 failed; 0 ignored' "$log/adapter.log"
dst=runtime/RyuPy.Runtime.Tests/PyExplicitCauseTests.cs
test ! -e "$dst"
cp "$d/PyExplicitCauseTests.cs" "$dst"
sha256sum "$d/PyExplicitCauseTests.cs" "$dst" >> "$log/injected.sha256"
dotnet test runtime/RyuPy.Runtime.Tests -c Release --filter 'FullyQualifiedName~PyExplicitCauseTests' \
  --logger 'trx;LogFileName=focused.trx' --results-directory "$log"
"$t/3.12.13/bin/python" -IBS - "$log/focused.trx" <<'PY'
import sys
import xml.etree.ElementTree as ET
rows = ET.parse(sys.argv[1]).findall('.//{*}UnitTestResult')
assert len(rows) == 6 and all(row.attrib['outcome'] == 'Passed' for row in rows)
PY
dotnet test runtime/RyuPy.Runtime.Tests -c Release --no-restore --no-build | tee "$log/full.log"
sha256sum -c "$log/injected.sha256"
