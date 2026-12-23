#!/usr/bin/env bash
# 两份固定归档，不使用当前检出的产品代码；不申请任何新授权。
set -euo pipefail
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
git merge-base --is-ancestor "$BASE" "$GITHUB_SHA"
test "$(git rev-parse "$BASE^{tree}")" = 3b990a6d0b161ea5e495dafb1abac6e0a8530820
test "$(git rev-parse "$BASE:crates")" = 961d376dbd363b48d5babce11793701990218f1e
test "$(git rev-parse "$BASE:runtime")" = bcf81a8c56a93b52f135fea65d42e0567e09980c
dir="$GITHUB_WORKSPACE/tests/validation/meta_cell"
e="$RUNNER_TEMP/meta-cell-evidence"
export META_TRIAL="$RUNNER_TEMP/meta-cell-trial"
mkdir "$e" "$META_TRIAL"
mkdir "$META_TRIAL"/{base,trial,wheels}
git rev-parse "$GITHUB_SHA" "$BASE" "$BASE^{tree}" | tee "$e/inputs"
for arm in base trial; do
  git archive "$BASE" | tar -xf - -C "$META_TRIAL/$arm"
done
sha256sum "$dir"/* "$META_TRIAL/base/Cargo.lock" | tee -a "$e/inputs"
cd "$META_TRIAL/trial"
echo "0321485b3fd8884d7669bf5a60ee4b41a0c7fc24d409ecaa96b30983d476a932  $dir/issuer.txt" | sha256sum -c -
git apply --check --whitespace=error-all "$dir/issuer.txt"
git apply --whitespace=error-all "$dir/issuer.txt"
if git apply --check --whitespace=error-all "$dir/issuer.txt" 2>"$e/repeat"; then exit 1; fi
sha256sum -c "$dir/sha256" | tee "$e/projection"
cd "$META_TRIAL"
unset RYUPY_RUNTIME_DIR PYTHONPATH PYTHONHOME VIRTUAL_ENV PYTHONOPTIMIZE
dotnet new globaljson --sdk-version 10.0.404 --roll-forward disable
test "$(dotnet --version)" = 10.0.404
rustc --version | grep '^rustc 1.99.1 '
for v in 3.9.25 3.12.13; do
  uv venv --managed-python --python "$v" "$META_TRIAL/cp-$v"
  "$META_TRIAL/cp-$v/bin/python" -IBS -c 'import sys;assert sys.version.split()[0]==sys.argv[1]' "$v"
done
export CP9="$META_TRIAL/cp-3.9.25/bin/python" CP12="$META_TRIAL/cp-3.12.13/bin/python"
export PYTHON="$CP12" CilEntryProbe=true
for arm in base trial; do
  cd "$META_TRIAL/$arm"
  export CARGO_TARGET_DIR="$META_TRIAL/$arm-target"
  cargo build --locked -p ryupy-cli --features native-type-factory,native-class-private
  cli="$CARGO_TARGET_DIR/debug/ryupy"
  mapfile -t dll < <(find "$CARGO_TARGET_DIR/debug/build" -type f -path '*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
  test "${#dll[@]}" = 1
  cp "${dll[0]}" "$META_TRIAL/$arm-cli.dll"
  sha256sum "$cli" "${dll[0]}" | tee -a "$e/inputs"
  "$CP12" -IBS "$dir/check.py" "$cli" "$arm" "$e/$arm" "${dll[0]}" | tee "$e/$arm.log"
done
test "$(grep -c 'refused E0300' "$e/base.log")" = 6
test "$(grep -c ' events ' "$e/trial.log")" = 12
"$CP12" -IBS "$dir/guards.py" "$cli" | tee "$e/guards"
cargo test --locked -p ryupy-mir --lib --features native-type-factory owned_type_ 2>&1 | tee "$e/mir.log"
grep -F '7 passed; 0 failed' "$e/mir.log"
# Stock default must be green. Feature arms must expose the exact same
# stock-only ABI discrepancy; any additional failure or any new skip fails.
for arm in default base trial; do
  cd "$META_TRIAL/base"
  enabled=true
  if test "$arm" = default; then enabled=false; fi
  if test "$arm" = trial; then cd "$META_TRIAL/trial"; fi
  status=0
  dotnet test runtime/RyuPy.Runtime.Tests -c Release -p:NativeTypeFactory="$enabled" \
    -p:CilEntryProbe="$enabled" --logger 'trx;LogFileName=full.trx' \
    --results-directory "$e/net-$arm" >"$e/net-$arm.log" 2>&1 || status=$?
  tail -15 "$e/net-$arm.log"
  if test "$arm" = default; then test "$status" = 0; else test "$status" = 1; fi
  "$CP12" -IBS "$dir/results.py" "$e/net-$arm/full.trx" "$arm" | tee -a "$e/summary"
  path="$PWD/runtime/RyuPy.Runtime.Tests/bin/Release/net10.0"
  cp "$path/RyuPy.Runtime.dll" "$META_TRIAL/$arm.dll"
done
mkdir "$META_TRIAL/abi"
cp "$dir/abi.csproj" "$dir/Program.cs" "$META_TRIAL/abi/"
dotnet run --project "$META_TRIAL/abi/abi.csproj" -- "$path/RyuPy.Runtime.Tests.dll" \
  "$META_TRIAL"/{default,base,trial}.dll | tee "$e/abi"
# Also measure the actual runtime payloads in the two CLI builds.
dotnet run --no-build --project "$META_TRIAL/abi/abi.csproj" -- "$path/RyuPy.Runtime.Tests.dll" \
  "$META_TRIAL"/{default,base-cli,trial-cli}.dll | tee "$e/cli-abi"
echo 'Stock ABI diagnostic reproduced; not a full feature pass or promotion' >> "$GITHUB_STEP_SUMMARY"
