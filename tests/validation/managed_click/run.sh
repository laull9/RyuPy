#!/usr/bin/env bash
# 四份固定归档，不使用当前检出的产品代码；不申请任何新授权。
set -euo pipefail
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
git merge-base --is-ancestor "$BASE" "$GITHUB_SHA"
test "$(git rev-parse "$BASE^{tree}")" = 8e9e60cefe3a629b121f750678463adb31711cef
test "$(git rev-parse "$BASE:crates")" = 961d376dbd363b48d5babce11793701990218f1e
test "$(git rev-parse "$BASE:runtime")" = 8a3ff49ed1f9c32dfcaca1465d7c5db66af51550
test "$(git rev-parse "$BASE:tests")" = 611b3f2a9ee759d4e6e5379c227b9e2d3bb6fdca
dir="$GITHUB_WORKSPACE/tests/validation/managed_click"
export CLICK_EVIDENCE="$RUNNER_TEMP/click-evidence"
e="$CLICK_EVIDENCE"
t="$RUNNER_TEMP/click-managed"
mkdir "$e" "$t"
mkdir "$t"/{stock,managed,diagnostic,unique,guard}
git rev-parse "$GITHUB_SHA" "$BASE" "$BASE^{tree}" | tee "$e/inputs"
(cd "$dir";sha256sum -c sha256) |tee "$e/checksums"
for arm in stock managed diagnostic unique;do
  git archive "$BASE" |tar x -C "$t/$arm"
  (
    cd "$t/$arm"
    sha256sum -c "$dir/base.sha" >"$e/$arm.before"
    if test "$arm" = stock; then exit 0;fi
    for patch in managed diagnostic unique;do
      git apply --check --whitespace=error-all "$dir/$patch.txt"
      git apply --whitespace=error-all "$dir/$patch.txt"
      if git apply --check --whitespace=error-all "$dir/$patch.txt" 2>>"$e/$arm-repeat";then exit 1;fi
      sha256sum -c "$dir/$patch.sha" >"$e/$arm-$patch.after"
      if test "$arm" = "$patch";then break;fi
    done
  )
done
cd "$t"
unset RYUPY_RUNTIME_DIR PYTHONHOME PYTHONPATH VIRTUAL_ENV PYTHONOPTIMIZE LD_PRELOAD
export DOTNET_ROOT="$DOTNET_INSTALL_DIR"
test "$(readlink -f "$(command -v dotnet)")" = "$DOTNET_ROOT/dotnet"
dotnet new globaljson --sdk-version 10.0.404 --roll-forward disable
test "$(dotnet --version)" = 10.0.404
rustc --version |grep '^rustc 1.99.1 '
for version in 3.9.25 3.12.13;do
  uv venv --managed-python --python "$version" "$t/$version"
  test "$("$t/$version/bin/python" -V)" = "Python $version"
done
export CP9="$t/3.9.25/bin/python" CP12="$t/3.12.13/bin/python"
export PYTHON="$CP12" ARCHIVE="$t/click-8.1.7.tar.gz"
url=$(awk -F'\t' '$1=="click" && $2=="8.1.7"{print $5}' stock/tests/projects/lock.tsv)
test "$url" = 'https://files.pythonhosted.org/packages/96/d3/f04c7bfcf5c1862a2a5b845c6b2b360488cf47af55dfa79c98f6a6bf98b5/click-8.1.7.tar.gz'
curl -fsS --retry 3 --max-time 120 "$url" -o "$ARCHIVE"
echo "ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de  $ARCHIVE"|sha256sum -c -
for version in 3.9.25 3.12.13;do
  "$t/$version/bin/python" -EBS "$t/stock/tests/projects/probes/run_click_text_lifecycle.py" "$ARCHIVE" >"$e/cp-$version"
  echo "e6da0e5e1cc48d7cd1b19e4633414148add65b90bff8599234f0c2125635cbff  $e/cp-$version"|sha256sum -c -
done
for arm in stock managed diagnostic unique;do
  cd "$t/$arm"
  export CARGO_TARGET_DIR="$t/$arm-target" CilEntryProbe=true
  if test "$arm" = stock;then export CilEntryProbe=false;fi
  if test "$arm" = unique;then
    cargo test --locked -p ryupy-codegen-cil --lib disambiguate_cores_avoids_original_and_generated_aliases |tee "$e/scope.log"
    grep -F '1 passed; 0 failed' "$e/scope.log"
  fi
  cargo build --locked -p ryupy-cli
  cli="$CARGO_TARGET_DIR/debug/ryupy"
  mapfile -t dll < <(find "$CARGO_TARGET_DIR/debug/build" -type f -path '*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
  test "${#dll[@]}" = 1
  runtime="${dll[0]}"
  sha256sum "$cli" "$runtime" |tee -a "$e/inputs"
  "$CP12" -IBS "$dir/check.py" "$cli" "$runtime" "$arm" jit |tee "$e/$arm.log"
done
# Same managed runtime sources; final step changes only colliding CLR MethodDef names.
prior=$(find "$t/managed-target/debug/build" -type f -path '*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
# The deterministic build may embed different source roots; pin each CLI to its own runtime.
sha256sum "$prior" "$runtime" |tee "$e/candidates"
# Old witnesses are exact same-mode publications, never execution authorities.
for mode in standalone onefile;do
  (
    cd "$t/diagnostic"
    export CARGO_TARGET_DIR="$t/diagnostic-target"
    mapfile -t old_runtime < <(find "$CARGO_TARGET_DIR/debug/build" -type f -path '*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    test "${#old_runtime[@]}" = 1
    "$CP12" -IBS "$dir/check.py" "$CARGO_TARGET_DIR/debug/ryupy" "${old_runtime[0]}" diagnostic "$mode" |tee "$e/original-$mode.log"
    test -f "$e/diagnostic-$mode/expected-red.json"
    test ! -e "$e/diagnostic-$mode/click_sample-plain.out"
  )
  "$CP12" -IBS "$dir/check.py" "$cli" "$runtime" unique "$mode" |tee "$e/$mode.log"
  cmp "$e/unique-jit/click_sample-plain.out" "$e/unique-$mode/click_sample-plain.out"
done
# The wrapped negative and module/ABI controls never replace the original-entry result.
sed -E 's#<ProjectReference Include=".*" />#<Reference Include="RyuPy.Runtime"><HintPath>RyuPy.Runtime.dll</HintPath></Reference>#' tests/projects/probes/TextDeclarationTests.csproj >"$t/guard/guard.csproj"
cat tests/projects/probes/TextDeclarationTests.cs "$dir/guard.cs" >"$t/guard/TextDeclarationTests.cs"
cp "$runtime" "$t/guard/RyuPy.Runtime.dll"
dotnet run --project "$t/guard/guard.csproj" -c Release |tee "$e/guard.log"
"$CP12" -IBS "$dir/check.py" "$cli" "$runtime" unique jit --controls |tee "$e/controls.log"
(cd "$e";find . -type f -print0|sort -z|xargs -0 sha256sum) >"$t/sha256"
cp "$t/sha256" "$e/"
