#!/usr/bin/env bash
# 一份锁定归档。先跑原编译器的真拒绝，再投影到另一个构建目标；从不覆盖用户检出。
set -euo pipefail
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
git merge-base --is-ancestor "$BASE" "$GITHUB_SHA"
D="$GITHUB_WORKSPACE/tests/validation/warm_issuer"
E="$RUNNER_TEMP/warm-evidence"
mkdir "$E"
export WARM_ARCHIVE="$RUNNER_TEMP/warm-original"
mkdir "$WARM_ARCHIVE"
test "$(git rev-parse "$BASE:crates")" = 7cd2d39c66887ee35cc727351f325d213a459ed7
test "$(git rev-parse "$BASE:runtime")" = a0dad09dd5dbeb09e39f9f644c3a9b7fb9da2bd9
test "$(git rev-parse "$BASE:tests/validation/instance_star")" = f02bc025a823cd950d00b8e4c2fa8726748b197b
git archive --format=tar "$BASE" | tar -xf - -C "$WARM_ARCHIVE"
git rev-parse "$BASE" "$BASE^{tree}" | tee "$E/base.txt"
cd "$WARM_ARCHIVE"
dotnet new globaljson --sdk-version 10.0.404 --roll-forward disable
test "$(dotnet --version)" = 10.0.404
rustc --version | grep '^rustc 1.99.1 '
for v in 3.9.25 3.12.13; do
  uv venv --managed-python --python "$v" "$RUNNER_TEMP/cp-$v"
done
old="$RUNNER_TEMP/cp-3.9.25/bin/python"
cp="$RUNNER_TEMP/cp-3.12.13/bin/python"
export CARGO_TARGET_DIR="$RUNNER_TEMP/warm-baseline"
cargo build --locked -p ryupy-cli
base_cli="$CARGO_TARGET_DIR/debug/ryupy"
sha256sum "$base_cli" | tee "$E/baseline.sha"
"$cp" -IBS "$D/fixture.py" "$base_cli" baseline | tee "$E/baseline.txt"
"$cp" -IBS "$D/project.py" | tee "$E/scope.txt"
export CARGO_TARGET_DIR="$RUNNER_TEMP/warm-trial"
cargo test --locked -p ryupy-driver --lib warm_receiver_real_link_and_mutants -- --nocapture | tee "$E/linked.log"
grep -F 'warm receiver: genuine post-link' "$E/linked.log"
grep -F '1 passed; 0 failed' "$E/linked.log"
cargo build --locked -p ryupy-cli
cli="$CARGO_TARGET_DIR/debug/ryupy"
sha256sum "$cli" | tee "$E/trial.sha"
if cmp -s "$base_cli" "$cli"; then exit 1; fi
# 相同输入，旧间隔负例、真实整包原诊断均不得丢失。
for v in 3.9.25 3.12.13; do
  py="$RUNNER_TEMP/cp-$v/bin/python"
  "$py" -IBS tests/validation/instance_star/named_first.py "$cli" | tee "$E/old-$v.txt"
  "$py" -IBS "$D/fixture.py" "$cli" | tee "$E/new-$v.txt"
done
"$cp" -IBS tests/validation/instance_star/source_receipt.py "$cli" "$old" | tee "$E/real.log"
"$cp" -IBS - <<'PY'
import json, os, re
from pathlib import Path
diag=json.loads((Path(os.environ['RUNNER_TEMP'])/'native-source-receipts/full-default.json').read_text())['stderr']
sites=re.findall(r"pyparsing/__init__\.py:(\d+:\d+)",diag)
assert sites==['134:19','136:22'] and diag.count('[E0100]')==2,diag[:1600]
print('unchanged upstream refusals',sites)
PY

# 必须先由未扩展的原版暖门真实接受正常入口、拒绝尾表达式；不靠静态猜测放宽。
"$cp" -IBS "$D/retry.py" "$cli" current | tee "$E/attempt.txt"
"$cp" -IBS "$D/retry_project.py" | tee "$E/retry-scope.txt"
cargo test --locked -p ryupy-driver --lib warm_receiver_real_link_and_mutants -- --nocapture | tee "$E/retry-linked.log"
grep -F 'warm receiver: genuine post-link' "$E/retry-linked.log"
grep -F '1 passed; 0 failed' "$E/retry-linked.log"
cargo build --locked -p ryupy-cli
sha256sum "$cli" | tee "$E/retry.sha"
if cmp -s "$E/retry.sha" "$E/trial.sha"; then exit 1; fi
for v in 3.9.25 3.12.13; do
  py="$RUNNER_TEMP/cp-$v/bin/python"
  "$py" -IBS -u "$D/retry.py" "$cli" trial | tee "$E/retry-$v.txt"
  "$py" -IBS tests/validation/instance_star/named_first.py "$cli" | tee "$E/prior-$v.txt"
done
mkdir "$E/post"
RUNNER_TEMP="$E/post" "$cp" -IBS tests/validation/instance_star/source_receipt.py "$cli" "$old" | tee "$E/retry-real.log"
"$cp" -IBS - "$E/post/native-source-receipts/full-default.json" <<'PY'
import json, re, sys
from pathlib import Path
row=json.loads(Path(sys.argv[1]).read_text())
assert re.findall(r"pyparsing/__init__\.py:(\d+:\d+)",row['stderr'])==['134:19','136:22'],row
assert row['stderr'].count('[E0100]')==2 and row['exit']==1 and not row['product']
print('retry trial: both original failures retained')
PY

# 第三段独立试验。公共发行包字节只读；四文件片段与完整原包结果分别留证。
"$cp" -IBS - "$RUNNER_TEMP/pair.tar.gz" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path('tests').resolve()))
import fetch_projects
row, = [s.split("\t") for s in fetch_projects.LOCK.read_text().splitlines() if s.startswith("pyparsing\t")]
assert row[:4]==['pyparsing','3.1.2','pyparsing-3.1.2.tar.gz','a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad']
assert row[4].startswith('https://files.pythonhosted.org/packages/')
assert fetch_projects.download(row[4],Path(sys.argv[1]))==row[3]
PY
"$cp" -IBS -u "$D/pair.py" "$RUNNER_TEMP/pair.tar.gz" "$cli" before | tee "$E/pair-before.txt"
"$cp" -IBS "$D/pair_project.py" | tee "$E/pair-scope.txt"
cargo test --locked -p ryupy-driver --lib pair_flow_real_link_and_mutants -- --nocapture | tee "$E/pair-link.log"
grep -F 'pair: two linked imports; 16 flow mutations refused' "$E/pair-link.log"
grep -F '1 passed; 0 failed' "$E/pair-link.log"
cargo build --locked -p ryupy-cli
sha256sum "$cli" | tee "$E/pair.sha"
if cmp -s "$E/retry.sha" "$E/pair.sha"; then exit 1; fi
for v in 3.9.25 3.12.13; do
  py="$RUNNER_TEMP/cp-$v/bin/python"
  "$py" -IBS -u "$D/pair.py" "$RUNNER_TEMP/pair.tar.gz" "$cli" after | tee "$E/pair-$v.txt"
  "$py" -IBS -u "$D/retry.py" "$cli" trial | tee "$E/pair-prior-$v.txt"
  "$py" -IBS tests/validation/instance_star/named_first.py "$cli" | tee "$E/pair-named-$v.txt"
done
mkdir "$E/pair-post"
RUNNER_TEMP="$E/pair-post" "$cp" -IBS tests/validation/instance_star/source_receipt.py "$cli" "$old" | tee "$E/pair-real.log"
"$cp" -IBS - "$E/pair-post/native-source-receipts/full-default.json" <<'PY'
import json, re, sys
from pathlib import Path
row=json.loads(Path(sys.argv[1]).read_text())
assert re.findall(r"pyparsing/__init__\.py:(\d+:\d+)",row['stderr'])==['134:19','136:22'],row
assert row['stderr'].count('[E0100]')==2 and row['exit']==1 and not row['product']
print('pair trial: both original failures retained')
PY
