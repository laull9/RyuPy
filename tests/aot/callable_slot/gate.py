"""检查无副作用的 callable 查询与调用时槽绑定；旧/新各重建自己的可执行文件。"""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from aot.bound_method_cache.gate import run_cases


def verify(case,stock,expected,off,on):
    if not stock:
        assert off == on == expected,(case,off,on,expected)
        return
    assert off == on != expected,(case,off,on,expected)
    if case == "main":
        assert b"no slot (True, True, False) []" in on
        assert b"'property' object is not callable" in on and b"builtin binding failed" in on
    elif case == "pipeline":
        assert b"registered [] 5 []" in on and b"'TypeError', 'TypeError'" in on
    else:
        assert on.count(b"records 0 [] False") == 2 and b"callable True accepted" in on


if __name__ == "__main__":
    run_cases(HERE,lambda stock: ("main","pipeline","consumer") if stock else
              ("main","pipeline","consumer","cycle"),verify)
