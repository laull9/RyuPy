"""待83b全门后的通用注解与星号机制测试输入；无产品实现或授权。"""
CASES = {
"ordered": {
"origin.py": """events=[]
def _note(label,value):
    events.append(label)
    return value
held=7
held: _note('held',str)
only: _note('only',int)
first: _note('first annotation',int)=_note('first rhs',3)
only=9
absent: _note('absent',float)
""",
"entry.py": """from origin import *
import origin as source
print(events,held,first,only)
print(list(source.__annotations__),source.__annotations__['held'] is str,hasattr(source,'absent'))
try: print(absent)
except NameError: print('absent')
""",
},
"relay": {
"origin.py": """class Shape: pass
selected: Shape=Shape()
placeholder: Shape
if selected is not None:
    state=11
    _scratch=1
else:
    state=12
    _scratch=2
placeholder=Shape()
""",
"relay.py": """from origin import *
state=99
spare: Shape
mirror: Shape=selected
class __hidden__: pass
""",
"entry.py": """from relay import *
from origin import Shape as Original
import relay,origin
print(Shape is Original,mirror is selected,type(placeholder) is Shape,state,origin.state)
print(list(relay.__annotations__),relay.__annotations__['spare'] is Shape,hasattr(relay,'spare'))
print(hasattr(relay,'__hidden__'))
""",
},
"retry": {
"journal.py":"attempts=0\nmarks=[]\n",
"origin.py": """import journal
journal.attempts=journal.attempts+1
def _record(tag,value):
    journal.marks.append((journal.attempts,tag))
    return value
value: _record('annotation',int)=_record('rhs',journal.attempts)
withheld: int
def _fail():
    if journal.attempts==1:
        raise ValueError('failed initialization')
_fail()
final=9
""",
"consumer.py":"from origin import *\n",
"entry.py": """import sys,journal
try: import consumer
except ValueError: print('failed', 'origin' in sys.modules,'consumer' in sys.modules,journal.marks)
import consumer,origin
print('retried',consumer.value,consumer.final,hasattr(consumer,'withheld'),list(origin.__annotations__),journal.marks)
""",
},
"old_static": {
"origin.py":"val: int=1\n",
"entry.py":"from origin import *\nprint(val)\n",
},
"external_protocol": {
"origin.py":"value: int=1\nmissing: int\n",
"entry.py": """import origin
origin.__annotations__={}
print('changed annotation mapping')
from origin import *
print(value)
""",
},
"reentry": {
"origin.py": "value: int=1\nmissing: int\nimport mutate\nother=2\n",
"mutate.py": "import origin\norigin.extra=3\nprint('extra published')\n",
"entry.py": "from origin import *\nprint(value,other,extra)\n",
},
"walrus": {
"origin.py":"missing: (published := int)\n",
"entry.py":"from origin import *\nprint(published is int)\n",
},
}
# 即时CP观察真实源模块字典键序（不作为native执行入口，也不替换原样CP stdout）。
ORDERS={
    "ordered": {"origin": ["events", "held", "first", "only"]},
    "relay": {"origin": ["Shape", "selected", "state", "placeholder"],
              "relay": ["Shape", "selected", "state", "placeholder", "mirror"]},
    "retry": {"origin": ["journal", "value", "final"],
              "consumer": ["journal", "value", "final"]},
}

CASES.update({
    "external_unbound": {
        "origin.py": "value: int=1\nmissing: int\n",
        "entry.py": "import origin\norigin.missing=4\nprint('external publication')\nfrom origin import *\nprint(value,missing)\n",
    },
    "explicit_relay": {
        "origin.py": "value: int=1\nmissing: int\n",
        "relay.py": "from origin import *\n__all__=['value']\n",
        "entry.py": "from relay import *\nprint(value)\n",
    },
    "facade_guard": {
        "pkg/__init__.py": "from .origin import *\n",
        "pkg/origin.py": "value: int=1\nmissing: int\n",
        "entry.py": "from pkg import *\nprint(value)\n",
    },
})
CASES["symlink"]=CASES["ordered"]
CASES["hardlink"]=CASES["ordered"]
