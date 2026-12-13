#!/usr/bin/env bash
# 原样模块与编译入口：只投影到临时归档，旧配置和新标记均经过实际 CLI。
set -euo pipefail
cp312=$1; cp39=$2
repo=$PWD
check="$repo/.github/validation/native_kinds"
e="$RUNNER_TEMP/evidence"
phase() { echo "$1" | tee "$e/stage"; }
tmp=$(mktemp -d "$RUNNER_TEMP"/kind.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
phase source
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
unset CARGO_TARGET_DIR RYUPY_RUNTIME_DIR
mkdir "$tmp/candidate" "$tmp/src"
git archive HEAD | tar -x -C "$tmp/candidate"
"$cp312" -IBS "$check/project.py" "$tmp/candidate" | tee "$e/projection.json"
cd "$tmp/candidate"
cp .github/validation/instance_coroutine/{keeper,subject}.py tests/aot/coroutine_super/pause.py "$tmp/src/"
cp "$check"/{main,exports,reject}.py "$tmp/src/"
cd "$tmp/src"
sha256sum *.py > "$e/inputs.sha256"
phase reference
for ref in 3.9.25 3.12.13; do
    p="$RUNNER_TEMP/$ref/bin/python"
    "$p" -IBS -c 'import sys; assert sys.implementation.name=="cpython" and sys.version.split()[0]==sys.argv[1]' "$ref"
    env -i LC_ALL=C.UTF-8 "$p" -BS main.py > "$e/cp.$ref" 2> "$e/cp.$ref.err"
    test ! -s "$e/cp.$ref.err"
    grep -Fx 'events [] [] []' "$e/cp.$ref"
    test "$(wc -l < "$e/cp.$ref")" = 17
done
cmp "$e/cp.3.9.25" "$e/cp.3.12.13"
sha256sum "$cp39" "$cp312" "$e/cp.3.12.13" > "$e/reference.sha256"
cd "$tmp/candidate"

phase runtime
dotnet test runtime/RyuPy.Runtime.Tests -c Release -p:NativeInspectKinds=true -p:NativeFrozenForward=true \
    --filter 'FullyQualifiedName~PyNativeInspectKindsTests|FullyQualifiedName~PyInspectTests|FullyQualifiedName~PyFunctionMetadataTests' \
    --logger 'trx;LogFileName=kinds.trx' --results-directory "$e" | tee "$e/runtime.log"
"$cp312" -IBS - "$e/kinds.trx" <<'PY'
import sys
import xml.etree.ElementTree as ET
rows = [n for n in ET.parse(sys.argv[1]).iter() if n.tag.endswith("}UnitTestResult")
        and "PyNativeInspectKindsTests" in n.get("testName", "")]
assert len(rows) == 10 and all(r.get("outcome") == "Passed" for r in rows), len(rows)
PY
phase mir
cargo test --locked -p ryupy-mir --features native-inspect-kinds --lib function_kind_requires_a_frozen_known_encoding 2>&1 | tee "$e/abi.log"
grep -F 'function_kind_requires_a_frozen_known_encoding ... ok' "$e/abi.log"
cargo test --locked -p ryupy-driver --features native-inspect-kinds,native-instance-factory,native-async-generators \
    --test inspect_kind_structure 2>&1 | tee "$e/mir.log"
grep -F 'native_tags_require_explicit_request_and_never_replace_bridge_tags ... ok' "$e/mir.log"
grep -F 'kind_is_definition_data_and_canonical_registration_follows_actual_creation ... ok' "$e/mir.log"

phase reader
# 独立 SDK 读器只读真实 PE 字节；不加载 .dll、不改写源码或任何编译产物。
mkdir "$tmp/review"
cp "$check/ReadKinds.cs" "$tmp/review/Program.cs"
cat > "$tmp/review/review.csproj" <<'PROJ'
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net10.0</TargetFramework>
    <Nullable>enable</Nullable>
    <ImplicitUsings>enable</ImplicitUsings>
  </PropertyGroup>
</Project>
PROJ
dotnet build "$tmp/review/review.csproj" -c Release -p:UseSharedCompilation=false | tee "$e/reader.log"
reader="$tmp/review/bin/Release/net10.0/review.dll"
sha256sum "$reader" "$check/ReadKinds.cs" > "$e/reader.sha256"
verify_pe() {
    local pe=$1 x=$2 arm=$3
    phase "pe-${4:-$arm}"
    sha256sum "$pe" > "$x/pe.sha256"
    # 固定原始的 49154059536 解析失败。不得吞掉编译失败、发布断言或不同的解析错误。
    if KINDS_PE="$pe" KINDS_ARM="$arm" cargo test --locked -p ryupy-codegen-cil \
        --test inspect_actual_pe -- --nocapture 2>&1 | tee "$x/pe.log"; then
        test "$arm" = on
        grep -F 'test result: ok. 1 passed; 0 failed;' "$x/pe.log"
    else
        status=("${PIPESTATUS[@]}")
        test "${status[*]}" = "101 0"
        grep -F 'panicked at crates/ryupy-codegen-cil/tests/inspect_actual_pe.rs:8:65:' "$x/pe.log"
        grep -F 'test result: FAILED. 0 passed; 1 failed;' "$x/pe.log"
        test "$(grep -cF 'Resolve(IndexOutOfRange { kind: "handler",' "$x/pe.log")" = 1
        echo '旧读器未完成，独立逐字节边界检查尚未通过。'
    fi
    phase "reader-${4:-$arm}"
    sha256sum -c "$x/pe.sha256"
    dotnet "$reader" "$pe" "$arm" "$x/pe.log" > "$x/official.json" 2> >(tee "$x/official.err" >&2)
    sha256sum -c "$x/pe.sha256"
    sha256sum -c "$e/reader.sha256"
    sha256sum -c "$e/$arm/toolchain.sha256"
}
for arm in off on; do
    phase "cli-$arm"
    x="$e/$arm"
    mkdir "$x"
    flags=native-instance-factory,native-async-generators
    if test "$arm" = on; then flags+=,native-inspect-kinds; fi
    cargo build --locked -p ryupy-cli --features "$flags" --message-format=json-render-diagnostics \
        > "$tmp/build.jsonl" 2> >(tee "$x/build.log" >&2)
    jq -es --arg arm "$arm" '
      [.[] | select(.reason=="compiler-artifact" and
        (.target.name | IN("ryupy","ryupy_driver","ryupy_mir","ryupy_hir","ryupy_codegen_cil"))) |
        {name:.target.name,features,package_id,executable}] as $crates |
      if ($crates | map(.name) | sort) ==
        ["ryupy","ryupy_codegen_cil","ryupy_driver","ryupy_hir","ryupy_mir"] and
        all($crates[] | select(.name!="ryupy_codegen_cil");
          ((.features | index("native-coroutines"))!=null) and
          ((.features | index("native-async-generators"))!=null)) and
        all($crates[] | select(.name | IN("ryupy","ryupy_driver","ryupy_hir"));
          (.features | index("native-instance-factory"))!=null) and
        all($crates[]; ((.features | index("native-inspect-kinds"))!=null)==
          (($arm=="on") and (.name | IN("ryupy","ryupy_driver","ryupy_mir"))))
      then $crates else error("feature/target mismatch") end' "$tmp/build.jsonl" > "$x/crates.json"
    cli=$(jq -er '.[] | select(.name=="ryupy") | .executable' "$x/crates.json")
    test "$cli" = "$tmp/candidate/target/debug/ryupy"
    driver=$(jq -er '.[] | select(.name=="ryupy_driver") | .package_id' "$x/crates.json")
    out=$(jq -ers --arg d "$driver" '
        [.[] | select(.reason=="build-script-executed" and .package_id==$d) | .out_dir] |
        if length==1 then .[0] else error("driver output ambiguous") end' "$tmp/build.jsonl")
    rt="$out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    sha256sum "$cli" "$rt" > "$x/toolchain.sha256"
    (
        cd "$tmp/src"
        sha256sum -c "$e/inputs.sha256"
        phase "main-$arm"
        "$cli" --native build main.py --instance-module subject --diagnostic-stages -o "$tmp/$arm" \
            2>&1 | tee "$x/main.log"
        phase "exports-$arm"
        "$cli" --native build exports.py -o "$tmp/exports-$arm" 2>&1 | tee "$x/exports.log"
        if test "$arm" = on; then
            phase reject-build
            "$cli" --native build reject.py -o "$tmp/reject" 2>&1 | tee "$x/reject.log"
        fi
        sha256sum -c "$e/inputs.sha256"
    )
    verify_pe "$tmp/$arm/internal/main.dll" "$x" "$arm"
done

# 同一 on CLI，先建单件。若此步失败仍在清理后执行原 JIT 检查，最后必须两路均通过。
mkdir "$e/onefile"
set +e
(
    set -euo pipefail
    phase onefile-build
    x="$e/onefile"
    cd "$tmp/src"
    sha256sum -c "$e/inputs.sha256"
    sha256sum -c "$e/on/toolchain.sha256"
    printf '%s\n' '{"schema_version":1,"modules":[{"module":"subject","files":[]},{"module":"keeper","files":[]},{"module":"pause","files":[]}]}' > "$x/resources.json"
    "$cli" --native build main.py --instance-module subject --resources "$x/resources.json" \
        --onefile -o "$tmp/release" > "$x/build.out" 2> "$x/build.err"
    sha256sum -c "$e/inputs.sha256"
    cd "$tmp/candidate"
    inputs=("$tmp/release/main.build"/attempt-*/main.dll)
    test "${#inputs[@]}" = 1
    verify_pe "${inputs[0]}" "$x" on onefile
    phase onefile-qualify
    "$cp312" -IBS "$check/onefile.py" qualify "$tmp" "$e"
)
built=$?
set -e
cp "$e/stage" "$e/onefile/build-stage"
echo "$built" > "$e/onefile/build-status"
phase move
cd "$tmp"
mv src retired
rm -rf -- "$tmp/retired" "$tmp/candidate" "$tmp/review" "$tmp/release" "$tmp/build.jsonl"
phase jit
"$cp312" -IBS "$check/run.py" "$tmp" "$e"
phase onefile-ready
test "$built" = 0
for mode in clean observe; do
    phase "onefile-$mode"
    "$cp312" -IBS "$check/onefile.py" "$mode" "$tmp" "$e"
done
phase complete
