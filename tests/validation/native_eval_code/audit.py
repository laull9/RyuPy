"""核查真实 ILC PE：按原 builder.py 的源码和文件名反查每个真实发布的委托，并核验 eval 独立准入。"""
import importlib.util
import json
from pathlib import Path
import sys

spec=importlib.util.spec_from_file_location("compile_audit",Path(__file__).resolve().parents[1]/"native_compile_object/audit.py")
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
pe=json.loads(Path(sys.argv[1]).read_bytes())
doc=json.loads(next(Path(sys.argv[2]).rglob("ryupy-artifact.json")).read_bytes())
wanted=audit.expected(Path(sys.argv[3]).read_text())
assert len(wanted)==3,wanted
scope=audit.RT+"PyCompiledExecObject::AdmitCompiledEvaluationSites[0;0;0]()->Void"
legacy=sys.argv[4]=="compile-only"
expected=audit.ADMIT if legacy else scope
other=scope if legacy else audit.ADMIT
assert not any(i["Op"]=="call" and i["Arg"]==other for m in pe["Methods"] for i in m["IL"])
print("ACTUAL_EVAL_PE",sys.argv[4],*audit.verify(pe,doc,wanted,expected))
