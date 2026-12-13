#!/usr/bin/env bash
# 真 CLI 的开关、普通模块与入口；拒绝是预期结果，不是顶层协程可用证明。
set -euo pipefail
arm=$1
e="$2/$arm"
cp=$3
mkdir "$e"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
unset RYUPY_RUNTIME_DIR
case "$arm" in
    default) flags=() ;;
    enabled) flags=(--features native-coroutines) ;;
    *) exit 2 ;;
esac
cargo build --locked -p ryupy-cli "${flags[@]}" --message-format=json-render-diagnostics \
    > "$tmp/build.jsonl" 2> >(tee "$e/build.log" >&2)
# 两次 cargo 共用依赖缓存；按本次实际产物认领各层，不靠 target 内时间戳或 glob。
jq -es --arg arm "$arm" '
   [.[] | select(.reason=="compiler-artifact" and
     (.target.name | IN("ryupy","ryupy_driver","ryupy_mir","ryupy_hir","ryupy_codegen_cil"))) |
      {name:.target.name,features,package_id,executable}] as $crates |
   if ($crates | map(.name) | sort) ==
      ["ryupy","ryupy_codegen_cil","ryupy_driver","ryupy_hir","ryupy_mir"] and
      all($crates[] | select(.name!="ryupy_codegen_cil");
        ((.features | index("native-coroutines"))!=null)==($arm=="enabled") and
        (.features | index("native-async-generators"))==null)
   then $crates else error("feature/target mismatch") end' "$tmp/build.jsonl" > "$e/crates.json"
cli=$(jq -er '.[] | select(.name=="ryupy") | .executable' "$e/crates.json")
test "$cli" = "$PWD/target/debug/ryupy"
driver=$(jq -er '.[] | select(.name=="ryupy_driver") | .package_id' "$e/crates.json")
out=$(jq -ers --arg d "$driver" '
    [.[] | select(.reason=="build-script-executed" and .package_id==$d) | .out_dir] |
    if length==1 then .[0] else error("driver output ambiguous") end' "$tmp/build.jsonl")
rt="$out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
sha256sum "$cli" "$rt" > "$e/toolchain.sha256"
cd "$tmp"
# 同一 ModuleFile 的普通生成器，两种构建必须实际发射和执行。
printf 'def series(x):\n    yield x\n    yield x + 1\n' > subject.py
printf 'import subject\nprint(list(subject.series(41)))\n' > main.py
sha256sum main.py subject.py >> "$e/inputs"
"$cp" -BS main.py > "$e/cp.out" 2> "$e/cp.err"
test -s "$e/cp.out"
test ! -s "$e/cp.err"
"$cli" --native build main.py --instance-module subject --diagnostic-stages -o "$tmp/jit" > "$e/jit.log" 2>&1
test "$(find jit -mindepth 1 -maxdepth 1 -printf '%f\n' | LC_ALL=C sort)" = $'internal\nmain'
test -x jit/main
cp jit/internal/.ryupy-layout.json "$e/layout.json"
jq -e '. == {schema_version:1,kind:"ryupy-application-layout",payload_mode:"canonical-v1",
              entry:"main",entry_kind:"apphost"}' "$e/layout.json"
cp jit/internal/module-environment.json "$e/"
jq -e '([.modules[] | select(.compiled) | .module] | sort) == ["__main__","subject"] and
       [.modules[] | select(.execution=="InstanceGlobals" and .reason=="explicit-instance"
            and .ordinary_name_handlers and .relative_from_import and (.provider_namespace | not)) |
        .module] == ["subject"]' "$e/module-environment.json"
cmp "$rt" jit/internal/RyuPy.Runtime.dll
find jit/internal \( -name RyuPy.CPython.dll -o -iname '*libpython*' -o -name ryupy-cpython.json \
    -o -name cpython-provider.json \) -print > "$e/provider-files"
test ! -s "$e/provider-files"
sha256sum jit/main jit/internal/main.dll jit/internal/RyuPy.Runtime.dll >> "$e/inputs"
jit/main > "$e/jit.out" 2> "$e/jit.err"
test ! -s "$e/jit.err"
cmp "$e/cp.out" "$e/jit.out"
echo "PASS $arm module-generator" | tee "$e/results"

reject() {
    local name=$1 wanted=$2 rc=0
    shift 2
    "$cli" --native "$@" -o "$tmp/$name" > "$e/$name.out" 2> "$e/$name.err" || rc=$?
    test "$rc" -eq 1
    grep -F '[E0100]' "$e/$name.err" | grep -F "$wanted"
    # 允许预检日志，但绝不允许出现已生成的托管代码、可执行文件或成功清单。
    test ! -f "$name"
    if test -d "$name"; then
        find "$name" -type f \( -iname '*.dll' -o -executable -o -name ryupy-artifact.json \) -print > "$e/$name.emitted"
        test ! -s "$e/$name.emitted"
    fi
    echo "PASS $arm rejected-$name" | tee -a "$e/results"
}
async='实例模块首切暂不支持异步函数'
printf 'import subject\n' > main.py
if test "$arm" = default; then
    printf 'class C:\n    async def task(self):\n        return 1\n' > subject.py
    sha256sum main.py subject.py >> "$e/inputs"
    reject method "$async" main.py --mode jit --instance-module subject
fi
printf 'async def task():\n    return 1\n' > subject.py
printf '%s\n' '{"schema_version":1,"modules":[{"module":"subject","files":[]}]}' > resources.json
sha256sum main.py subject.py resources.json >> "$e/inputs"
reject module "$async" main.py --mode jit --instance-module subject
reject entry "$async" subject.py --mode jit --instance-module __main__
reject module-aot "$async" build main.py --aot --resources resources.json --instance-module subject
reject entry-aot '只允许普通 ModuleFile，不能选择入口' build main.py --aot --resources resources.json --instance-module __main__
