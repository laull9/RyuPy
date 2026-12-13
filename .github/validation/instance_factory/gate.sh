#!/usr/bin/env bash
# 仅向一次性源码树投影候选，旧特性、单元合同、执行与搬迁分桶。
set -euo pipefail
cp312=$1
cp39=$2
e="$RUNNER_TEMP/evidence"
phase() { echo "$1" | tee "$e/stage"; }
phase projection
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
tmp=$(mktemp -d "$RUNNER_TEMP"/factory.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
git archive "$GITHUB_SHA" | tar -x -C "$tmp"
cd "$tmp"
root="$PWD"
unset CARGO_TARGET_DIR RYUPY_RUNTIME_DIR
check=.github/validation/instance_factory
suite=tests/aot/instance_coroutine_contract
"$cp312" -IBS "$check/project.py" | tee "$e/projection.json"
mkdir "$suite"
cp .github/validation/instance_coroutine/{keeper,main,retry,subject,check}.py "$suite/"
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
phase prior-feature
bash tests/aot/coroutine_super/roles.sh enabled "$e" "$cp312"
"$cp312" -IBS "$suite/check.py" --cp "$cp312" --cli "$root/target/debug/ryupy" \
    --evidence "$e/baseline"
phase projection-controls
cargo test --locked -p ryupy-driver --lib --features native-instance-factory module_factory::tests:: \
    -- --test-threads=1 --nocapture 2>&1 | tee "$e/driver.log"
grep -F 'test result: ok. 4 passed; 0 failed;' "$e/driver.log"
for test in linked_before_mutation borrowed_tree_and_foreign_settings ast_cannot_borrow_direct_definition explicit_resource_anchor; do
    grep -F "module_factory::tests::$test ... ok" "$e/driver.log"
done
phase projection-cli
cargo build --locked -p ryupy-cli --features native-instance-factory --message-format=json-render-diagnostics \
    > "$tmp/build.jsonl" 2> >(tee "$e/build.log" >&2)
# 两次 cargo 共用依赖缓存；按本次实际产物认领各层，不靠 target 内时间戳或 glob。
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
phase projection-execute
"$cp312" -IBS "$check/run.py" "$cli" "$rt" "$e" "$cp312" 2>&1 | tee "$e/results"
sha256sum -c "$e/toolchain.sha256"
phase complete
