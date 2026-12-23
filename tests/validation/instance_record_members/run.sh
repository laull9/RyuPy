#!/usr/bin/env bash
# 独立目标与源码；试验载荷只能写入已核前像的新归档，不叠加任何暖星号或元数据投影。
set -euo pipefail
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
git merge-base --is-ancestor "$BASE" "$GITHUB_SHA"
test "$(git rev-parse "$BASE^{tree}")" = 771f80fb71c458a652d70d21423fd73fb5da5de6
test "$(git rev-parse "$BASE:crates")" = 961d376dbd363b48d5babce11793701990218f1e
test "$(git rev-parse "$BASE:runtime")" = f37b63024bcf094a3f8ea7e8a9ed5fb9e46620c2
DIR="$GITHUB_WORKSPACE/tests/validation/instance_record_members"
E="$RUNNER_TEMP/record-evidence"
A="$RUNNER_TEMP/record-original"
export RECORD_TRIAL="$RUNNER_TEMP/record-trial"
mkdir "$A" "$E" "$RECORD_TRIAL"
git rev-parse "$GITHUB_SHA" "$BASE" "$BASE^{tree}" | tee "$E/inputs"
git archive "$BASE" | tar -xf - -C "$A"
# 旧门只存在于原归档，避免其自身 check.py 与原有投影的目标冲突。
git archive "$BASE" -- . ':!tests/validation/instance_record' | tar -xf - -C "$RECORD_TRIAL"
cd "$RUNNER_TEMP"
dotnet new globaljson --sdk-version 10.0.404 --roll-forward disable
test "$(dotnet --version)" = 10.0.404
rustc --version | grep '^rustc 1.99.1 '
for v in 3.9.25 3.12.13; do
  uv venv --managed-python --python "$v" "$RUNNER_TEMP/cp-$v"
done
cp="$RUNNER_TEMP/cp-3.12.13/bin/python"
cd "$RECORD_TRIAL"
"$cp" -IBS "$A/tests/validation/instance_record/project.py" | tee "$E/fields"
"$cp" -IBS "$DIR/project.py" | tee "$E/projection"
if "$cp" -IBS "$DIR/project.py" >"$E/repeat" 2>&1; then exit 1; fi
sha256sum "$DIR"/* Cargo.lock | tee -a "$E/inputs"
dist="$RUNNER_TEMP/pyparsing-3.1.2.tar.gz"
"$cp" -IBS - "$dist" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd() / 'tests'))
import fetch_projects as f
row, = [s.split('\t') for s in f.LOCK.read_text().splitlines() if s.startswith('pyparsing\t')]
assert row[:3] == ['pyparsing', '3.1.2', 'pyparsing-3.1.2.tar.gz']
assert row[3] == 'a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad'
assert row[4].startswith('https://files.pythonhosted.org/packages/')
assert f.download(row[4], Path(sys.argv[1])) == row[3]
PY
gate="$DIR/check.py"
old="$RECORD_TRIAL/tests/validation/instance_record/check.py"
cat "$DIR/contract.json" | tee "$E/contract.json"
cd "$A"
export CARGO_TARGET_DIR="$RUNNER_TEMP/record-base-target"
cargo build --locked -p ryupy-cli
base="$CARGO_TARGET_DIR/debug/ryupy"
sha256sum "$base" "$dist" | tee -a "$E/inputs"
for v in 3.9.25 3.12.13; do
  "$RUNNER_TEMP/cp-$v/bin/python" -IBS "$gate" "$dist" "$base" base | tee "$E/base-$v"
done
cd "$RECORD_TRIAL"
export CARGO_TARGET_DIR="$RUNNER_TEMP/record-trial-target"
dotnet test runtime/RyuPy.Runtime.Tests -c Release --filter 'FullyQualifiedName~NamedTuple|FullyQualifiedName~InstanceRecord|FullyQualifiedName~PyLexicalClass|FullyQualifiedName~PyInstanceClass|FullyQualifiedName~InstanceStar' -v normal | tee "$E/dotnet"
grep -F 'Passed RyuPy.Runtime.Tests.PyInstanceRecordTests.' "$E/dotnet"
cargo test --locked -p ryupy-driver --lib instance_record_ | tee "$E/linked"
grep -F 'test instance_record_tests::instance_record_member_identity_cannot_be_substituted ... ok' "$E/linked"
cargo build --locked -p ryupy-cli
cli="$CARGO_TARGET_DIR/debug/ryupy"
dotnet build tests/validation/foreach_pe_audit/PeAudit.csproj -c Release -o "$RUNNER_TEMP/pe"
pe="$RUNNER_TEMP/pe/PeAudit.dll"
export RECORD_AUDIT="$pe"
sha256sum "$cli" "$pe" | tee -a "$E/inputs"
if cmp -s "$base" "$cli"; then exit 1; fi
for v in 3.9.25 3.12.13; do
  "$RUNNER_TEMP/cp-$v/bin/python" -IBS "$old" "$dist" "$cli" "$pe" | tee "$E/old-$v"
  "$RUNNER_TEMP/cp-$v/bin/python" -IBS "$gate" "$dist" "$cli" | tee "$E/trial-$v"
done
