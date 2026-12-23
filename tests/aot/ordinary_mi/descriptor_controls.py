"""独立四单元普通菱形；原始 Python 对照检验实际描述符身份，不按装饰器拼写换包装器。"""
ROOT = """class Origin:
    @staticmethod
    def add(x):
        return x + 4
    @classmethod
    def owner(cls):
        return cls.__name__
    @property
    def total(self):
        return self.weight()
    raw_total = total
    def weight(self):
        return 3
"""
ARM = """from seed import Origin as Head
class {name}(Head):
    def weight(self):
        return {mult} * super().weight() + {extra}
"""
JOIN = """from row_impl import Row as A
from col_impl import Column as B
class Panel({order}):
    pass
"""
ENTRY = """from result import Panel
from seed import Origin
p=Panel()
print('static', Origin.add(1), Panel.add(2), p.add(3))
print('class', Origin.owner(), Panel.owner(), p.owner())
print('property', Origin.total is Origin.raw_total, Panel.total is Origin.total, p.total, p.raw_total)
"""
EXPECTED = {
    "forward": b"static 5 6 7\nclass Origin Panel Panel\nproperty True True 9 9\n",
    "inverse": b"static 5 6 7\nclass Origin Panel Panel\nproperty True True 10 10\n",
    "cross_kind": b"class identities Origin Panel Panel\nalias 9 10\n",
    "module_shadow": b"module entered\nuser module decorator\nshadow ok 6\n",
    "class_shadow": b"module entered\nuser class decorator\nshadow ok 6\n",
    "dynamic_expression": b"factory evaluated\nfactory called\nresult 8\n",
    "private_alias": b"mangled decorator ran\nresult 8\n",
    "custom_builtins": b"custom fallback ran\nresult 8\n",
    "stacked": b"stack evaluated\nresult 8\n",
}
CP39_OVERRIDES = {"custom_builtins": b"result 8\n"}
NEGATIVE={"module_shadow":"identity","class_shadow":"identity","dynamic_expression":"static","stacked":"static","private_alias":"static","custom_builtins":"static"}
def graph(case):
    if case not in EXPECTED: raise ValueError(case)
    out=dict(seed=ROOT,row_impl=ARM.format(name="Row",mult=1,extra=1),
             col_impl=ARM.format(name="Column",mult=2,extra=2),
             result=JOIN.format(order="B,A" if case=="inverse" else "A,B"),entry=ENTRY)
    if case=="cross_kind":
        out["seed"]="""from builtins import classmethod as staticmethod
from builtins import staticmethod as factory
class Origin:
    @staticmethod
    def who(cls): return cls.__name__
    @factory
    def increment(n): return n+7
"""
        out["entry"]="from result import Panel\nfrom seed import Origin\nprint('class identities', Origin.who(), Panel.who(), Panel().who())\nprint('alias', Panel.increment(2), Panel().increment(3))\n"
    elif case in ("module_shadow","class_shadow"):
        d="def staticmethod(f):\n    print('user %s decorator')\n    return f\n" % case.split("_")[0]
        root="class Origin:\n"
        if case=="module_shadow": root=d+root
        else: root+="".join("    "+s+"\n" for s in d.splitlines())
        out["seed"]="print('module entered')\n"+root+"    @staticmethod\n    def value(self): return 6\n"
        out["entry"]="from result import Panel\nprint('shadow ok', Panel().value())\n"
    elif case in ("private_alias","custom_builtins"):
        if case=="private_alias":
            prefix=("from builtins import staticmethod as __wrap\ndef _Origin__wrap(f):\n"
                    "    print('mangled decorator ran')\n    return f\n")
            marker="__wrap"
        else:
            prefix=("def override(f):\n    print('custom fallback ran')\n    return f\n"
                    "__builtins__={'staticmethod': override}\n")
            marker="staticmethod"
        out["seed"]=prefix+"class Origin:\n    @"+marker+"\n    def value(self=None): return 8\n"
        out["entry"]="from result import Panel\nprint('result', Panel().value())\n"
    elif case in ("dynamic_expression","stacked"):
        if case=="dynamic_expression":
            pattern="def effect():\n    print('factory evaluated')\n    def apply(f):\n        print('factory called')\n        return f\n    return apply\n"
            wraps="    @effect()\n"
        else:
            pattern="def wrapper(f):\n    print('stack evaluated')\n    return f\n"
            wraps="    @wrapper\n    @staticmethod\n"
        out["seed"]=pattern+"class Origin:\n"+wraps+"    def value(" + ("self" if case=="dynamic_expression" else "")+"): return 8\n"
        out["entry"]="from result import Panel\nprint('result', Panel().value())\n"
    return out
