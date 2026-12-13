#!/usr/bin/env bash
# 在同一冻结的脚本上比较；只收取原始流、内容身份和 Native 清单。
set -Eeuo pipefail
cli=$1
e=$2
python312=$3
python313=$4
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$e" "$tmp/source" "$tmp/无源码 迁移" "$tmp/run"
cp "$(dirname "$0")"/{main.py,pause.py,subject.py,resources.json} "$tmp/source/"
phase() {
    step=$1
    echo "running $step" | tee "$e/result"
}
failed() {
    echo "FAILED $step at line $1; exit=$2" | tee "$e/result" >&2
}
trap 'failed "$LINENO" "$?"' ERR
phase reference
cd "$tmp/source"
for version in 3.12.13 3.13.3; do
    cp=$python312
    if [ "$version" = 3.13.3 ]; then cp=$python313; fi
    "$cp" -IBS -c 'import sys; assert sys.implementation.name=="cpython" and sys.version.split()[0]==sys.argv[1]' "$version"
    "$cp" -BS main.py > "$e/$version.out" 2> "$e/$version.err"
    test ! -s "$e/$version.err"
    echo "5ed1ba21afe01e0fd50af91b4dda3d590333796a82c320cf529b2fb7eb621fa5  $e/$version.out" | sha256sum -c -
done
# 不选实例域不可从 legacy 绕过词法帧校验。
phase legacy-rejection
rc=0
"$cli" --native main.py --mode jit -o "$tmp/legacy" > "$e/legacy.out" 2> "$e/legacy.err" || rc=$?
test "$rc" -eq 1
test ! -s "$e/legacy.out"
grep -F '[E0100]' "$e/legacy.err"
grep -F '生成器内零参 super' "$e/legacy.err"
# 真实 JIT 入口没有类方法合同，显式按实例选择也不能让模块级协程静默通过。
phase entry-rejection
printf 'async def task():\n    pass\n' > "$tmp/unrelated.py"
rc=0
"$cli" --native "$tmp/unrelated.py" --mode jit --instance-module __main__ -o "$tmp/entry" \
    > "$e/entry.out" 2> "$e/entry.err" || rc=$?
test "$rc" -eq 1
test ! -s "$e/entry.out"
grep -F '[E0100]' "$e/entry.err"
grep -F '异步函数' "$e/entry.err"
phase build-jit
"$cli" --native main.py --mode jit --instance-module subject -o "$tmp/jit" > "$e/jit.log" 2>&1
"$tmp/jit/main" > "$e/jit.out" 2> "$e/jit.err"
cmp "$e/3.12.13.out" "$e/jit.out"
test ! -s "$e/jit.err"
# --onefile 同时产生的 .dist 是 legacy 内层布局，不能替代独立标准目录验收。
phase build-directory
"$cli" --native build main.py --instance-module subject --resources resources.json --aot \
    -o "$tmp/standard" > "$e/directory.log" 2>&1
dist="$tmp/standard/main.dist"
test -f "$dist/internal/.ryupy-layout.json"
cp "$dist/internal/ryupy-artifact.json" "$e/directory-manifest.json"
"$python312" -IBS - "$e/directory-manifest.json" <<'PY'
import json, sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_bytes())
assert data["kind"] == "ryupy-native-aot-artifact"
assert data["application_layout"]["marker"] == "internal/.ryupy-layout.json"
assert len(data["modules"]) == 3
assert {row["name"] for row in data["modules"]} == {"__main__", "subject", "pause"}
assert [row["name"] for row in data["modules"] if row["environment_reason"] == "explicit-instance"] == ["subject"]
PY
mv "$dist" "$tmp/无源码 迁移/"
phase build-onefile
"$cli" --native build main.py --instance-module subject --resources resources.json --onefile \
    -o "$tmp/product" > "$e/onefile.log" 2>&1
mv "$tmp/product/main.onefile" "$tmp/无源码 迁移/"
phase remove-inputs
cd "$tmp/run"
rm -rf -- "$tmp/source" "$tmp/jit" "$tmp/standard" "$tmp/product" "$tmp/legacy"
for kind in dist onefile; do
    phase "run-$kind"
    product="$tmp/无源码 迁移/main.$kind"
    test -x "$product/main"
    test -z "$(find "$product" \( -iname '*.py' -o -iname '*.pyc' -o -iname '*libpython*' -o -iname '*cpython*' \) -print -quit)"
    sha256sum "$product/main" > "$e/$kind.sha256"
    readelf -d "$product/main" > "$e/$kind.elf"
    if grep -i 'libpython' "$e/$kind.elf"; then false; fi
    env -i PATH=/missing PYTHONHOME=/missing PYTHONPATH=/missing HOME="$PWD" LC_ALL=C.UTF-8 \
        "$product/main" > "$e/$kind.out" 2> "$e/$kind.err"
    cmp "$e/3.12.13.out" "$e/$kind.out"
    test ! -s "$e/$kind.err"
done
echo PASS > "$e/result"
