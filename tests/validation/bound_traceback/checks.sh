#!/usr/bin/env bash
set -euo pipefail
test "$(pwd -P)" = "$RUNNER_TEMP/tb-B"
log="$RUNNER_TEMP/logs"
export PYTHON="$RUNNER_TEMP/3.12.13/bin/python"
dotnet test runtime/RyuPy.Runtime.Tests -c Release --logger 'trx;LogFileName=all.trx' --results-directory "$log" | tee "$log/all.log"
dotnet test runtime/RyuPy.Runtime.Tests -c Release -p:TraceAdapterTest=true --filter 'FullyQualifiedName~PyWithTracebackTests' \
  --logger 'trx;LogFileName=scope.trx' --results-directory "$log"
"$PYTHON" -IBS - "$log" <<'PY'
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
root = Path(sys.argv[1])
for name in ("all", "scope"):
    rows = ET.parse(root / (name + ".trx")).findall(".//{*}UnitTestResult")
    focus = [row for row in rows if "PyWithTracebackTests." in row.get("testName")]
    assert len(focus) == (6 if name == "all" else 1) and all(row.get("outcome") == "Passed" for row in focus)
    if name == "all":
        assert any("ProducedAssemblyHasOnlyApprovedV1BridgesAndNoCoreInitializers" in row.get("testName")
                   and row.get("outcome") == "Passed" for row in rows)
PY
