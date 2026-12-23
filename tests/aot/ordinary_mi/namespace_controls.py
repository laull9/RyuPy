"""只用独立用户模块，区分类域里当时的值与全局名/以后替换的方法；没有包名适配。"""
ROOT = """class Origin:
    phase = 'first'
    snapshot = phase
    phase = 'last'
    preserved = snapshot
    def work(self):
        return self.phase + '/' + self.preserved
    original = work
    also_original = original
    def chain(self):
        return 'origin'
"""
ARM = """from source_root import Origin as Head
class {name}(Head):
    description = '{kind}'
    label = description
    def chain(self):
        return '{kind}/' + super().chain()
"""
JOIN = """from source_left import ArmLeft as L
from source_right import ArmRight as R
class Panel({order}):
    caption = 7
    previous = caption
    caption = 9
"""
ENTRY = """from source_join import Panel
from source_root import Origin
obj = Panel()
print('fields', Origin.phase, Origin.snapshot, Origin.preserved, Panel.caption, Panel.previous, obj.label)
print('functions', Origin.original is Origin.work, Origin.also_original is Origin.original, Panel.original is Origin.work)
print('calls', obj.original(), obj.chain())
before = Origin.original
def replacement(self):
    return 'updated'
Origin.work = replacement
print('replacement', Origin.original is before, Origin.work is replacement, obj.original(), obj.work())
"""
EXPECTED = {
    "left_first": b"fields last first first 9 7 left\nfunctions True True True\ncalls last/first left/right/origin\nreplacement True True last/first updated\n",
    "right_first": b"fields last first first 9 7 right\nfunctions True True True\ncalls last/first right/left/origin\nreplacement True True last/first updated\n",
    "effectful_field": b"field executed\nresult 17\n",
    "decorated_method": b"decorator executed\nresult 29\n",
    "outer_before_local": b"result global local\n",
}
NEGATIVE = frozenset({"effectful_field","decorated_method","outer_before_local"})

def graph(case):
    if case not in EXPECTED:
        raise ValueError(case)
    out = dict(source_root=ROOT,
               source_left=ARM.format(name="ArmLeft",kind="left"),
               source_right=ARM.format(name="ArmRight",kind="right"),
               source_join=JOIN.format(order="R,L" if case=="right_first" else "L,R"),
               entry=ENTRY)
    if case in NEGATIVE:
        out["source_join"]=JOIN.format(order="L,R").split("    caption",1)[0]+"    pass\n"
        out["source_left"]=out["source_left"].split("    description",1)[0]+"    pass\n"
        out["source_right"]=out["source_right"].split("    description",1)[0]+"    pass\n"
    if case=="effectful_field":
        out["source_root"]="def make():\n    print('field executed')\n    return 17\nclass Origin:\n    value=make()\n"
        out["entry"]="from source_join import Panel\nprint('result', Panel.value)\n"
    elif case=="decorated_method":
        out["source_root"]=("def wrapped(f):\n    print('decorator executed')\n    return f\nclass Origin:\n"
                            "    @wrapped\n    def value(self): return 29\n")
        out["entry"]="from source_join import Panel\nprint('result', Panel().value())\n"
    elif case=="outer_before_local":
        out["source_root"]="name='global'\nclass Origin:\n    observed=name\n    name='local'\n"
        out["entry"]="from source_join import Panel\nprint('result', Panel.observed, Panel.name)\n"
    return out
