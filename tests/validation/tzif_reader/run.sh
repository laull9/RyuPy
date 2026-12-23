#!/usr/bin/env bash
# 三份固定归档，不使用当前检出的产品代码；不申请任何新授权。
set -euo pipefail
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
git merge-base --is-ancestor "$BASE" "$GITHUB_SHA"
test "$(git rev-parse "$BASE^{tree}")" = 8e9e60cefe3a629b121f750678463adb31711cef
test "$(git rev-parse "$BASE:crates")" = 961d376dbd363b48d5babce11793701990218f1e
test "$(git rev-parse "$BASE:runtime")" = 8a3ff49ed1f9c32dfcaca1465d7c5db66af51550
dir="$GITHUB_WORKSPACE/tests/validation/tzif_reader"
export TZ_EVIDENCE="$RUNNER_TEMP/tzif-reader-evidence"
e="$TZ_EVIDENCE"
export TZ_TRIAL="$RUNNER_TEMP/tzif-reader-trial"
mkdir "$e" "$TZ_TRIAL"
mkdir "$TZ_TRIAL"/{base,pre,trial,wheels}
git rev-parse "$GITHUB_SHA" "$BASE" "$BASE^{tree}" | tee "$e/inputs"
for arm in base pre trial; do
  git archive "$BASE" | tar -xf - -C "$TZ_TRIAL/$arm"
done
sha256sum "$dir"/* "$TZ_TRIAL/base/Cargo.lock" | tee -a "$e/inputs"
(cd "$dir"; sha256sum -c sha256) | tee "$e/verifier"
for arm in base pre trial; do
  cd "$TZ_TRIAL/$arm"
  sha256sum -c "$dir/base.sha" >"$e/$arm.initial"
  test ! -e runtime/RyuPy.Runtime/PyStructIntegers.cs
  if test "$arm" = base; then continue; fi
  for x in fixed class-safe leaf index lexical struct slots; do
    if test "$x" = slots && test "$arm" = pre; then break; fi
    git apply --check --whitespace=error-all "$dir/$x.txt"
    git apply --whitespace=error-all "$dir/$x.txt"
    if git apply --check --whitespace=error-all "$dir/$x.txt" 2>>"$e/$arm-repeat"; then exit 1; fi
  done
  sha256sum -c "$dir/$arm.sha" >"$e/$arm.final"
done
cd "$TZ_TRIAL"
unset RYUPY_RUNTIME_DIR PYTHONPATH PYTHONHOME VIRTUAL_ENV PYTHONOPTIMIZE
dotnet new globaljson --sdk-version 10.0.404 --roll-forward disable
test "$(dotnet --version)" = 10.0.404
rustc --version | grep '^rustc 1.99.1 '
for v in 3.9.25 3.12.13; do
  uv venv --managed-python --python "$v" "$TZ_TRIAL/cp-$v"
  "$TZ_TRIAL/cp-$v/bin/python" -IBS -c 'import sys;assert sys.version.split()[0]==sys.argv[1]' "$v"
done
export CP9="$TZ_TRIAL/cp-3.9.25/bin/python" CP12="$TZ_TRIAL/cp-3.12.13/bin/python"
export PYTHON="$CP12" CilEntryProbe=true
for arm in base pre trial; do
  cd "$TZ_TRIAL/$arm"
  export CARGO_TARGET_DIR="$TZ_TRIAL/$arm-target"
  test ! -e "$CARGO_TARGET_DIR"
  phase="$arm"
  features=()
  if test "$arm" = base; then
    phase=stock
  else
    flag=native-type-factory,native-class-private,native-instance-class-read,native-leaf-tuple,native-leaf-index,native-struct-integers
    if test "$arm" = trial; then flag="$flag,native-leaf-list-slots"; fi
    features=(--features "$flag")
  fi
  echo "$phase ${features[*]}" | tee -a "$e/inputs"
  cargo build --locked -p ryupy-cli "${features[@]}"
  cli="$CARGO_TARGET_DIR/debug/ryupy"
  mapfile -t dll < <(find "$CARGO_TARGET_DIR/debug/build" -type f -path '*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
  test "${#dll[@]}" = 1
  cp "${dll[0]}" "$TZ_TRIAL/$arm-cli.dll"
  sha256sum "$cli" "${dll[0]}" | tee -a "$e/inputs"
  "$CP12" -IBS "$dir/check.py" "$phase" "$cli" "${dll[0]}" | tee "$e/$phase.log"
done
cmp "$e/stock-zone.cp" "$e/pre-zone.cp"
cmp "$e/stock-zone.cp" "$e/trial-zone.cp"
test "$(grep -c ' ok ' "$e/trial.log")" = 20
test "$(grep -c ' refusal ' "$e/trial.log")" = 8
test "$(grep -c ' refusal ' "$e/pre.log")" = 2
test "$(grep -c 'real package rejection' "$e/trial.log")" = 2
(cd "$e"; sha256sum ./*) > "$TZ_TRIAL/results.sha"
cp "$TZ_TRIAL/results.sha" "$e/"
