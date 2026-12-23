#!/usr/bin/env bash
# 只在临时 worktree 应用试验层。主分支、普通 CLI、OneFile 不接入。
set -euo pipefail
cd "$W"
test "$W" = "$RUNNER_TEMP/trial"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test "$(dotnet --version)" = 10.0.404
test "$(uname -m)" = x86_64
test "$(cat tests/pinned-python.txt)" = 3.12.13
export TMPDIR="$RUNNER_TEMP"
export CP="$IO_PBS/bin/python3.12" PATH="$IO_PBS/bin:$PATH"
export CARGO_TARGET_DIR="$RUNNER_TEMP/cargo"
export PIPE_RUNTIME="$PIPE_GATE_DIR/built/bin/RyuPy.Runtime/release"
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV RYUPY_RUNTIME_DIR RYUPY_TEST_CIL_ENTRIES DOTNET_STARTUP_HOOKS
unset RestoreSources RestoreFallbackFolders CustomBeforeMicrosoftCommonTargets PIPE_MD_ONLY ProcessPipes31213V1

emit() {
  cargo test --locked -p ryupy-driver --features ryupy-codegen-cil/process-pipes-cp31213-v1 \
    --lib private_pipe_shape_50191f -- --nocapture 2>&1 | tee "$E/emit-$1.log"
  grep -Fq '1 passed; 0 failed' "$E/emit-$1.log"
  grep -Fq "arm=$1 inspect=" "$E/emit-$1.log"
}

if [ "$1" = core ]; then
  test -z "$(git status --porcelain)"
  mkdir "$PIPE_GATE_DIR"
  cp "$O/guest.py" "$O/legacy.py" "$PIPE_GATE_DIR/"
  cargo build --locked -p ryupy-cli --bin ryupy
  CLI="$CARGO_TARGET_DIR/debug/ryupy"
  "$CLI" --native build "$PIPE_GATE_DIR/legacy.py" -o "$PIPE_GATE_DIR/stock"
  sha256sum "$CLI" "$PIPE_GATE_DIR/stock/internal/"{legacy,RyuPy.Runtime}.dll | tee "$E/stock.sha256"
  "$CP" -IBS - <<'PY'
import os,pathlib,subprocess
root=pathlib.Path(os.environ["PIPE_GATE_DIR"])/"stock"
p=subprocess.run([root/"legacy"],env=dict(DOTNET_ROOT=os.environ["DOTNET_ROOT"],PATH=""),
                 input=b"",capture_output=True,timeout=30)
assert (p.returncode,p.stdout,p.stderr)==(0,b"False False\n",b""),(p.returncode,p.stdout,p.stderr[:500])
print("stock",repr(p.stdout))
PY
  "$CP" -IBS "$O/overlay.py" | tee "$E/overlay.txt"
  cargo test --locked -p ryupy-codegen-cil --features process-pipes-cp31213-v1 \
    --lib entry_mode::tests -- --nocapture 2>&1 | tee "$E/shape.log"
  grep -Fq '2 passed; 0 failed' "$E/shape.log"
  emit jit
  grep -Fq 'arm=aot inspect=' "$E/emit-jit.log"
  dotnet build runtime/RyuPy.Runtime/RyuPy.Runtime.csproj -c Release --disable-build-servers \
    -p:ProcessPipes31213V1=true --artifacts-path "$PIPE_GATE_DIR/built"
  cp -r "$O/inspect" "$PIPE_GATE_DIR/check"
  dotnet build "$PIPE_GATE_DIR/check/Inspect.csproj" -c Release --disable-build-servers -o "$PIPE_GATE_DIR/inspect"
  sha256sum "$PIPE_RUNTIME/RyuPy.Runtime.dll" "$PIPE_GATE_DIR/inspect/Inspect.dll" >"$E/helpers.sha256"
  test -s "$PIPE_RUNTIME/RuntimeDependencies.props"
  ! cmp -s "$PIPE_GATE_DIR/stock/internal/RyuPy.Runtime.dll" "$PIPE_RUNTIME/RyuPy.Runtime.dll"
  export RestoreSources="$IO_FEED" NuGetAudit=false CppCompilerAndLinker=gcc
  "$CP" -IBS -u "$O/launch.py" 2>&1 | tee "$E/core.log"
  "$CP" -IBS - "$(dirname "$LOCK")" <<'PY'
import os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from locked import PACKS,ILC,verify
for name,expected in PACKS.items():
    verify(Path(os.environ["NUGET_PACKAGES"])/name/ILC/f"{name}.{ILC}.nupkg",expected)
PY
  sha256sum -c "$E/helpers.sha256" "$E/stock.sha256"
  grep -Fq '"per_arm":' "$E/core.log"
  echo '仅试验宿主 JIT / NativeAOT 目录；每种 3 份精确输出、1 份终端诊断部分匹配、8 份拒绝。非默认 CLI、非 OneFile。' >> "$GITHUB_STEP_SUMMARY"
elif [ "$1" = markdown ]; then
  sha256sum -c "$E/helpers.sha256" "$E/stock.sha256"
  file="$PIPE_GATE_DIR/Markdown-3.5.2.tar.gz"
  curl --proto '=https' --retry 3 --retry-all-errors -fsSL \
    https://files.pythonhosted.org/packages/11/28/c5441a6642681d92de56063fa7984df56f783d3f1eba518dc3e7a253b606/Markdown-3.5.2.tar.gz -o "$file"
  "$CP" -IBS "$O/md.py"
  export PIPE_MD_ONLY=1
  emit markdown
  export RestoreSources="$IO_FEED" NuGetAudit=false
  "$CP" -IBS -u "$O/launch.py" markdown 2>&1 | tee "$E/optional-md.log"
  grep -Fq '"raw_encodings": 2' "$E/optional-md.log"
else
  exit 2
fi
