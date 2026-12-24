from pathlib import Path
import runpy
import sys
source=Path(__file__).resolve().parents[2]/"tools/instance-cell-real23/check.py"
original=source.read_text()
a='    if sdk != "10.0.403":'
b='    if sdk != "10.0.404":'
assert original.count(a)==original.count("10.0.403")==1
adapted=original.replace(a,b)
assert adapted.replace(b,a)==original
checker=source.with_name("check_sdk404.py");checker.write_text(adapted)
ns=runpy.run_path(str(checker))
cli,cp39,sha=sys.argv[1:]
owned="version='active'\nnamespace=globals()\n"+ns["FACTORY"]
ns["measure"]("owned_cells_shared",cli,cp39,sha,{"plugin.py":owned.encode()},ns["PROBE"]+ns["SHARED_ENTRY"])
print("OLD_AUTO_DIRECT_GLOBALS_AND_CELL_RECEIPT_UNCHANGED",flush=True)
