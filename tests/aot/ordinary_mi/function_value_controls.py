"""真实普通 def 的绑定、同名冒用、失败重试和类体内消费的独立对照。"""
import runpy
from pathlib import Path
contracts=runpy.run_path(str(Path(__file__).with_name("namespace_value_controls.py")))
def graph(case):
    if case in ("forward","inverse"):
        return {k:v.replace("ORDER","B,A" if case=="inverse" else "A,B") for k,v in contracts["BASE"].items()}
    if case in ("compiled_function","native_function","retry"):return contracts["graph"](case)
    files=contracts["graph"]("compiled_function")
    if case=="fresh_retry":
        files=contracts["graph"]("retry")
        files["entry"]=files["entry"].replace("defs.incoming=state.old\n","").replace("print('old',Z.field is state.old","print('fresh',Z.field is defs.incoming,Z.field is state.old")
    elif case=="public_rebind":
        files["origin"]="from defs import incoming as read\nimport switch\nprint('module entered')\nclass Root:\n    field=read\n"
        files["switch"]="import defs\ndefs.incoming=None\n"
        files["entry"]="from defs import incoming as first\nfrom join import Z\nimport defs\nz=Z()\nprint('frozen',defs.incoming is None,Z.field is first,z.field() is z)\n"
    elif case=="same_name":
        files["other"]="def incoming(self): return 17\n"
        files["entry"]="import defs,other\ndefs.incoming=other.incoming\nfrom join import Z\nprint('other',Z.field is other.incoming,Z().field())\n"
    elif case=="active_provider":
        files["defs"]+="from origin import Root\n"
        files["entry"]="import defs\nfrom join import Z\nz=Z()\nprint('active',Z.field is defs.incoming,z.field() is z)\n"
    else:raise ValueError(case)
    return files

def output(case):
    if case in ("forward","inverse"):
        return (b"before True True True 23\nbound True True True True\nmro "
            +(b"True False [3, 8]" if case=="forward" else b"False True (3, 8)")
            +b"\nfrozen True True\nshadow manual True\nagain True\n")
    if case in ("compiled_function","native_function","retry"):return contracts["output"](case)
    return {"fresh_retry":b"first failed\ndistinct True\nmodule entered\nfresh True False True\n",
            "public_rebind":b"module entered\nfrozen True True True\n",
            "same_name":b"module entered\nother True 17\n",
            "active_provider":b"module entered\nactive True True\n"}[case]
