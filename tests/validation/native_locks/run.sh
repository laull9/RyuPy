#!/usr/bin/env bash
# 固定产品的原始失败和独立原生锁投影；归档均为一次性目录。
set -euo pipefail
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
git merge-base --is-ancestor "$BASE" "$GITHUB_SHA"
test "$(git rev-parse "$BASE^{tree}")" = 771f80fb71c458a652d70d21423fd73fb5da5de6
test "$(git rev-parse "$BASE:crates")" = 961d376dbd363b48d5babce11793701990218f1e
test "$(git rev-parse "$BASE:runtime")" = f37b63024bcf094a3f8ea7e8a9ed5fb9e46620c2
dir="$GITHUB_WORKSPACE/tests/validation/native_locks"
e="$RUNNER_TEMP/lock-evidence"
export LOCK_TRIAL="$RUNNER_TEMP/lock-trial"
mkdir "$RUNNER_TEMP/lock-base" "$LOCK_TRIAL" "$e"
git rev-parse "$GITHUB_SHA" "$BASE" "$BASE^{tree}" | tee "$e/inputs"
for arm in base trial; do
  git archive "$BASE" | tar -xf - -C "$RUNNER_TEMP/lock-$arm"
done
sha256sum "$dir"/* Cargo.lock | tee -a "$e/inputs"
cd "$RUNNER_TEMP"
dotnet new globaljson --sdk-version 10.0.404 --roll-forward disable
test "$(dotnet --version)" = 10.0.404
rustc --version | grep '^rustc 1.99.1 '
for v in 3.9.25 3.12.13; do
  uv venv --managed-python --python "$v" "$RUNNER_TEMP/cp-$v"
  "$RUNNER_TEMP/cp-$v/bin/python" -IBS -c 'import sys;assert sys.version.split()[0]==sys.argv[1]' "$v"
done
cp="$RUNNER_TEMP/cp-3.12.13/bin/python"
cd "$LOCK_TRIAL"
"$cp" -IBS "$dir/project.py" | tee "$e/projection"
if "$cp" -IBS "$dir/project.py" >"$e/repeat" 2>&1; then exit 1; fi
for arm in base trial; do
  cd "$RUNNER_TEMP/lock-$arm"
  export CARGO_TARGET_DIR="$RUNNER_TEMP/lock-$arm-target"
  if test "$arm" = trial; then
    dotnet test runtime/RyuPy.Runtime.Tests -c Release --filter 'FullyQualifiedName~PyNativeLockTests|FullyQualifiedName~PyThread' -v normal | tee "$e/dotnet"
    grep -F 'Passed RyuPy.Runtime.Tests.PyNativeLockTests.' "$e/dotnet"
  fi
  cargo build --locked -p ryupy-cli
  "$cp" -IBS "$dir/check.py" "$arm" "$CARGO_TARGET_DIR/debug/ryupy" "$RUNNER_TEMP/cp-3.9.25/bin/python" | tee "$e/$arm"
done
test "$(awk '/^inputs /{print $4}' "$e/base")" != "$(awk '/^inputs /{print $4}' "$e/trial")"
