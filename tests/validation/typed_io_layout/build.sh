#!/usr/bin/env bash
# Linux x64，.NET 10 SDK；仅向新建实验目录写入，产品树不打补丁。
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
cli=$(realpath "$1")
pbs=$(realpath "$2")
sdist=$(realpath "$3")
# 先核验本次工具链。正式 CI 还须由发行方和归档清单锁定整个发行包。
[[ "$(dotnet --version)" == 10.0.404 ]]
printf '%s  %s\n' 703725ff8eb8d24d2af6c0de8664c9a6df41e7e512619fb2dd51884796f2c8c0 "$pbs/bin/python3.12" \
  3c545afc70ea7d93ba58545ec5632b1d877959932f9a4dba09c345b79c261e80 "$pbs/lib/libpython3.12.so.1.0" \
  ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de "$sdist" | sha256sum --check
sha256sum "$cli"
mkdir "$4"
out=$(realpath "$4")
: "${DOTNET_ROOT:?require DOTNET_ROOT}"
export DOTNET_EnableDiagnostics=0 MSBUILDDISABLENODEREUSE=1 DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER=1
export DOTNET_PROCESSOR_COUNT=2 UseSharedCompilation=false PYTHONDONTWRITEBYTECODE=1 LC_ALL=C.UTF-8
python="$pbs/bin/python3.12"
cd "$out"
mkdir -p src/runtime
for p in RyuPy.CPython RyuPy.Runtime;do
  tar -C "$repo/runtime" --exclude=bin --exclude=obj -cf - "$p" | tar -C src/runtime -xf -
done
cp "$repo/runtime/Directory.Build.props" src/runtime/
build() {
  dotnet build "$1" -c Release --disable-build-servers -m:1 -p:UseSharedCompilation=false -p:RunAnalyzers=false
  cp -a "$(dirname "$1")/bin/Release/net10.0" "$2"
}
build src/runtime/RyuPy.CPython/RyuPy.CPython.csproj baseline
(cd src && git apply --unidiff-zero --include=runtime/RyuPy.Runtime/PyIOBinary.cs "$repo/tests/validation/bytesio_foreign/isolated.patch")
build src/runtime/RyuPy.Runtime/RyuPy.Runtime.csproj binary
"$python" -I -BS - <<'PY' "$here"
from pathlib import Path
import sys
p = Path("src/runtime/RyuPy.Runtime/PyTraceback.cs")
s = p.read_text()
needle = "        ProductPush(_depth);"
if s.count(needle) != 1:
    raise ValueError("unexpected PushFrameCore")
p.write_text(s.replace(needle, (Path(sys.argv[1]) / "receipt.inc").read_text() + needle))
PY
build src/runtime/RyuPy.Runtime/RyuPy.Runtime.csproj traced
sh "$repo/runtime/RyuPy.CPython/native/build.sh" "$pbs" "$out/shim" 3.12
cc -fPIC -shared -O2 -Wall -Wextra -Werror -I"$pbs/include/python3.12" -I"$pbs/include" "$here/abi.c" -L"$pbs/lib" '-Wl,-rpath,$ORIGIN/python/lib' -lpython3.12 -o layout.so
cc -O2 -Wall -Wextra -Werror -UNDEBUG -I"$pbs/include/python3.12" -I"$pbs/include" "$here/check_symbols.c" -L"$pbs/lib" -Wl,-rpath,"$pbs/lib" -lpython3.12 -o check_symbols
./check_symbols "$pbs"
sdk=$(dotnet --version)
refs=()
for ref in "$DOTNET_ROOT"/packs/Microsoft.NETCore.App.Ref/10.*/ref/net10.0/*.dll baseline/RyuPy.CPython.dll baseline/RyuPy.Runtime.dll;do refs+=("-r:$ref");done
mkdir observer
cp baseline/*.dll observer/
dotnet "$DOTNET_ROOT/sdk/$sdk/Roslyn/bincore/csc.dll" -target:exe -nologo -nullable:enable -out:observer/RyuPy.CPython.Tests.dll "${refs[@]}" -optimize+ -langversion:latest "$here/CarrierObserver.cs"
for arm in D E;do
  mkdir "$arm"
  opts=()
  if [[ "$arm" == D ]];then opts=(-define:CARRIER_CONTROL);fi
  dotnet "$DOTNET_ROOT/sdk/$sdk/Roslyn/bincore/csc.dll" -target:exe -nologo -nullable:enable -out:"$arm/RyuPy.CPython.Tests.dll" "${refs[@]}" "${opts[@]}" -optimize+ -langversion:latest "$here/Program.cs" "$here/Symbol.cs"
done
export RYUPY_RUNTIME_DIR="$out/baseline"
"$python" -I -BS "$here/gate.py" "$cli" "$pbs" "$sdist"
