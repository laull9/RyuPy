"""方法构造仅在实际 CP 来源与已知观察上报告；旧产物同样需构建、删源和搬迁。"""
from pathlib import Path
import contextlib,hashlib,inspect,os,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from aot.bound_method_cache.gate import run_cases

def verify(case,stock,ref,off,on):
    if stock:
        assert off==on==b"method constructor absent\n" and off!=ref
        return "旧版无构造器"
    if case=="lexical" and os.environ.get("METHODTYPE_LEXICAL")!="1":
        assert off==on!=ref and on.count(b"super(): no arguments")==4 and b"indirect RuntimeError super(): no arguments" in on and b"outer ('boundary', 'H')" in on,(ref,off,on)
        return "默认不授予词法 super，非 CPython 成功"
    assert off==on==ref,(case,ref,off,on)
if __name__=="__main__":
    src=inspect.getsource(contextlib._BaseExitStack._create_exit_wrapper).encode()
    assert hashlib.sha256(src).hexdigest()=="35e9a6beb6156b0d508156153a0f94b702db55c17a0c6a068b74de2a62e53561"
    assert src in (HERE/"original.py").read_bytes()
    cases=lambda old: ("main",) if old else (("lexical",) if os.environ.get("METHODTYPE_LEXICAL")=="1" else ("main","relay","ownership","original","lexical"))
    run_cases(HERE,cases,verify)
