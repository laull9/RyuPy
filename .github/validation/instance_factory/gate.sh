#!/usr/bin/env bash
# 真实 checkout 三臂：默认、仅原生协程、独立实例工厂；拒绝与运行分开验收。
set -euo pipefail
cp312=$1
cp39=$2
e="$RUNNER_TEMP/evidence"
phase() { echo "$1" | tee "$e/stage"; }
phase checkout
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
git diff --exit-code
git diff --cached --exit-code
tmp=$(mktemp -d "$RUNNER_TEMP"/factory.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
root="$PWD"
unset CARGO_TARGET_DIR RYUPY_RUNTIME_DIR
check="$root/.github/validation/instance_factory"
# 编译直接使用签出的仓库。只复制预言脚本和 Python 输入，避免在源码树落下临时文件。
suite="$tmp/tests/aot/instance_coroutine_contract"
prior="$tmp/tests/aot/coroutine_super"
mkdir -p "$suite" "$prior"
cp .github/validation/instance_coroutine/{keeper,main,retry,subject,check}.py "$suite/"
cp tests/aot/coroutine_super/{main,subject,pause}.py "$prior/"
sha256sum Cargo.lock crates/ryupy-{cli,driver,hir}/Cargo.toml \
    crates/ryupy-driver/src/{lib,linked_compile,instance_modules,module_factory,module_factory_tests}.rs \
    crates/ryupy-hir/src/{lib,instance_factory,instance_globals,instance_aot,lower,lower_entry}.rs \
    tests/aot/coroutine_super/roles.sh "$prior"/*.py "$suite"/*.py > "$e/inputs.sha256"
phase oracles
"$cp312" -IBS "$suite/check.py" --cp "$cp312" --evidence "$e/oracle"
(
    cp tests/aot/coroutine_super/pause.py "$suite/"
    cd "$suite"
    "$cp39" -IBS -c 'import sys; assert sys.implementation.name=="cpython" and sys.version_info[:3]==(3,9,25)'
    sha256sum "$cp312" "$cp39" ./*.py > "$e/reference.sha256"
    for name in main retry; do
        env -i LC_ALL=C.UTF-8 "$cp39" -BS "$name.py" > "$e/$name.39.out" 2> "$e/$name.39.err"
        test ! -s "$e/$name.39.err"
        cmp "$e/oracle/cp-$name.py.out" "$e/$name.39.out"
    done
)
for arm in default enabled; do
    phase "factory-off-$arm"
    bash tests/aot/coroutine_super/roles.sh "$arm" "$e" "$cp312"
    jq -e 'all(.[]; (.features | index("native-instance-factory"))==null)' "$e/$arm/crates.json"
    "$cp312" -IBS "$suite/check.py" --cp "$cp312" --cli "$root/target/debug/ryupy" \
        --evidence "$e/baseline-$arm"
    sha256sum -c "$e/$arm/toolchain.sha256"
    flags=()
    if test "$arm" = enabled; then flags=(--features native-coroutines); fi
    cargo test --locked -p ryupy-hir --lib "${flags[@]}" coroutine_tests 2>&1 | tee "$e/$arm/hir.log"
    grep -F 'coroutine_identity_is_feature_gated_and_never_a_synchronous_function ... ok' "$e/$arm/hir.log"
done
phase diagnostics
# 只归一真实 JIT 失败目录中的每次进程号和临时路径。诊断、行列与摘要一字不改。
"$cp312" -IBS - "$e" <<'PY'
from pathlib import Path
import re
import sys


def diagnostics(arm, case):
    root = Path(sys.argv[1]) / ("baseline-" + arm)
    assert not (root / (case + ".out")).read_bytes()
    data = (root / (case + ".err")).read_text()
    if case.endswith("-jit"):
        footer = r"JIT失败诊断目录：/[^\n]+/" + re.escape(case) + r"\.build-[0-9]+-[0-9]+/attempt\n\Z"
        data, count = re.subn(footer, "", data)
        assert count == 1, data
    assert "[E0100]" in data
    if case.startswith("module-"):
        assert "./subject.py:15:1" in data
    return data


for case in ("module-jit", "module-aot", "entry-jit", "entry-aot"):
    assert diagnostics("default", case) == diagnostics("enabled", case), case
    print("PASS", case, "factory-off")
PY
phase factory-controls
cargo test --locked -p ryupy-hir --lib --features native-instance-factory \
    -- coroutine_tests lexical_super_tests 2>&1 | tee "$e/hir.log"
grep -F 'coroutine_identity_is_feature_gated_and_never_a_synchronous_function ... ok' "$e/hir.log"
grep -F 'lexical_super_resume_never_promotes_sibling_or_nested_coroutines ... ok' "$e/hir.log"
cargo test --locked -p ryupy-driver --lib --features native-instance-factory module_factory::tests:: \
    -- --test-threads=1 --nocapture 2>&1 | tee "$e/driver.log"
grep -F 'test result: ok. 4 passed; 0 failed;' "$e/driver.log"
for test in linked_before_mutation borrowed_tree_and_foreign_settings ast_cannot_borrow_direct_definition explicit_resource_anchor; do
    grep -F "module_factory::tests::$test ... ok" "$e/driver.log"
done
phase factory-cli
cargo build --locked -p ryupy-cli --features native-instance-factory --message-format=json-render-diagnostics \
    > "$tmp/build.jsonl" 2> >(tee "$e/build.log" >&2)
# 三次 cargo 共用依赖缓存；按本次实际产物认领各层，不靠 target 内时间戳或 glob。
jq -es '
   [.[] | select(.reason=="compiler-artifact" and
     (.target.name | IN("ryupy","ryupy_driver","ryupy_mir","ryupy_hir","ryupy_codegen_cil"))) |
      {name:.target.name,features,package_id,executable}] as $crates |
   if ($crates | map(.name) | sort) ==
      ["ryupy","ryupy_codegen_cil","ryupy_driver","ryupy_hir","ryupy_mir"] and
      all($crates[] | select(.name!="ryupy_codegen_cil");
        ((.features | index("native-coroutines"))!=null)==true and
        (.features | index("native-async-generators"))==null) and
      all($crates[] | select(.name | IN("ryupy","ryupy_driver","ryupy_hir"));
        (.features | index("native-instance-factory"))!=null)
   then $crates else error("feature/target mismatch") end' "$tmp/build.jsonl" > "$e/crates.json"
cli=$(jq -er '.[] | select(.name=="ryupy") | .executable' "$e/crates.json")
test "$cli" = "$root/target/debug/ryupy"
driver=$(jq -er '.[] | select(.name=="ryupy_driver") | .package_id' "$e/crates.json")
out=$(jq -ers --arg d "$driver" '
    [.[] | select(.reason=="build-script-executed" and .package_id==$d) | .out_dir] |
    if length==1 then .[0] else error("driver output ambiguous") end' "$tmp/build.jsonl")
rt="$out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
sha256sum "$cli" "$rt" > "$e/toolchain.sha256"
phase factory-class
# 原类方法由原词法角色批准；不得借新工厂语法，反过来也不能破坏既有合同。
(
    cd "$prior"
    env -i LC_ALL=C.UTF-8 "$cp312" -BS main.py > "$e/class.cp" 2> "$e/class.cp.err"
    test -s "$e/class.cp"
    test ! -s "$e/class.cp.err"
    "$cli" --native main.py --mode jit --instance-module subject -o "$tmp/class" > "$e/class.log" 2>&1
    cmp "$rt" "$tmp/class/internal/RyuPy.Runtime.dll"
    "$tmp/class/main" > "$e/class.jit" 2> "$e/class.jit.err"
    cmp "$e/class.cp" "$e/class.jit"
    test ! -s "$e/class.jit.err"
)
phase factory-execute
(
    cd "$tmp"
    "$cp312" -IBS "$check/run.py" "$cli" "$rt" "$e" "$cp312" 2>&1 | tee "$e/results"
)
sha256sum -c "$e/toolchain.sha256"
sha256sum -c "$e/inputs.sha256"
git diff --exit-code
git diff --cached --exit-code
phase complete
