"""验证逃逸裸函数和移装方法的声明类与实时接收者；旧产品也构建并搬迁真 OneFile。"""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from aot.bound_method_cache.gate import run_cases

def verify(case, stock, expected, off, on):
    if case=="rebound":
        # 既有动态基能力本身仍不覆盖裸函数；新签发不能使原有效绑定调用编译失败。
        assert expected==b"replacement\nreplacement\n" and off==on==b"replacement\nRuntimeError\n"
        return "签发拒绝；保留动态基旧边界，非 CPython 成功"
    if not stock:
        assert off==on==expected,(case,off,on,expected)
        return
    assert off==on!=expected,(off,on,expected)
    assert b"bound ('root', 'a') ('middle', 'a')" in on and b"super(): no arguments" in on
    assert b"live ('root', 'a') ('root', 'a')" in on

if __name__=="__main__":
    run_cases(HERE,lambda stock:("main","rebound") if stock else ("main","chain","rebound"),verify)
