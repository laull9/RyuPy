"""通用普通import绑定与真实星号覆盖的原样区别；特殊静态消费者单列负控制。"""
CASES={
"module_alias":{
"initial.py":"label='initial'\n",
"other.py":"label='other'\n",
"origin.py":"import other as provider\nabsent:int\n",
"entry.py":"""import initial as provider
def current(): return provider.label
print('before',current())
from origin import *
print('after',current(),provider.label)
""",
},
"value_alias":{
"initial.py":"value=['old']\n",
"origin.py":"key=13\nabsent:int\n",
"entry.py":"""from initial import value as key
def frozen(arg=key): return arg
def current(): return key
print('before',current(),frozen())
from origin import *
print('after',current(),frozen())
""",
},
"ordinary_flow_alias":{
"initial.py":"value=4\n",
"origin.py":"if True:\n key=11\nelse:\n key=12\n",
"entry.py":"""from initial import value as key
def current(): return key
print('before',current())
from origin import *
print('after',current())
""",
},
"same_actual_module":{
"other.py":"label='same'\n",
"origin.py":"import other as provider\nabsent:int\n",
"entry.py":"""import other as provider
saved=provider
from origin import *
print(provider is saved,provider.label)
""",
},
"failure_retry":{
"initial.py":"label='initial'\n",
"other.py":"label='other'\n",
"journal.py":"attempt=0\n",
"origin.py":"""import journal
import other as provider
absent:int
journal.attempt=journal.attempt+1
def _test():
    if journal.attempt==1: raise ValueError('retry')
_test()
""",
"consumer.py":"""import initial as provider
def current(): return provider.label
print('before',current())
from origin import *
print('after',current())
""",
"entry.py":"""import sys,journal
try: import consumer
except ValueError: print('failed',journal.attempt,'origin' in sys.modules,'consumer' in sys.modules)
import consumer
print('retried',journal.attempt,consumer.current())
""",
},
"old_static_sibling":{
"p/__init__.py":"",
"p/peer.py":"value=7\n",
"p/origin.py":"from .peer import value\n",
"p/consumer.py":"from .peer import value\nfrom .origin import *\nprint(value)\n",
"entry.py":"import p.consumer\n",
},
"class_base_guard":{
"initial.py":"class Base: pass\n",
"origin.py":"class Alias: pass\nabsent:int\n",
"entry.py":"""from initial import Base as Alias
class Before(Alias): pass
prior=Alias
from origin import *
class After(Alias): pass
print(Before.__bases__[0] is prior,After.__bases__[0] is Alias,Alias is prior)
""",
},
"namedtuple_guard":{
"origin.py":"Record=7\nabsent:int\n",
"entry.py":"""from typing import NamedTuple as Record
class Point(Record):
    x:int
prior=Record
from origin import *
print(Point(3).x,Record,prior is not None)
""",
},
"dataclass_guard":{
"origin.py":"marker=8\nabsent:int\n",
"entry.py":"""from dataclasses import dataclass as marker
@marker
class Value:
    x:int
from origin import *
print(Value(3).x,marker)
""",
},
"exception_guard":{
"origin.py":"Fault=ValueError\nabsent:int\n",
"entry.py":"""from re import error as Fault
try: raise Fault('before')
except Fault: print('before caught')
from origin import *
try: raise ValueError('after')
except Fault: print('after caught')
""",
},
}
"""后续实际target/source同一relay的首次序、星号后普通import及旧静态边界预备。"""
EXTRA={
"relay_alias":{
"initial.py":"label='initial'\n",
"other.py":"label='other'\n",
"origin.py":"import other as provider\nabsent:int\n",
"relay.py":"""import initial as provider
before=provider.label
from origin import *
after=provider.label
""",
"entry.py":"""from relay import *
import relay
print(before,after,provider.label,provider is relay.provider,hasattr(relay,'absent'))
""",
},
"later_import":{
"initial.py":"label='initial'\n",
"other.py":"label='other'\n",
"origin.py":"import other as provider\nabsent:int\n",
"entry.py":"""from origin import *
first=provider
import initial as provider
print('first',first.label,'last',provider.label,first is provider)
""",
},
"old_hidden_alias":{
"initial.py":"value=4\n",
"origin.py":"class __ordinary__: pass\nif True:\n key=11\nelse:\n key=12\n",
"entry.py":"""from initial import value as key
print('before',key)
from origin import *
print('after',key)
""",
},
"old_static_different":{
"initial.py":"value=4\n",
"origin.py":"key=11\n",
"entry.py":"from initial import value as key\nfrom origin import *\nprint(key)\n",
},
"annotation_consumer_guard":{
"initial.py":"value=int\n",
"origin.py":"Key=str\nabsent:int\n",
"entry.py":"""from initial import value as Key
def echo(x: Key) -> Key: return x
from origin import *
print(echo(3),echo.__annotations__['x'] is int,Key is str)
""",
},
}

CASES.update(EXTRA)
for name in ("symlink_receiver","hardlink_receiver"):
    CASES[name]={
        "initial.py":"value=4\n",
        "origin.py":"key=11\nabsent:int\n",
        "consumer.py":"from initial import value as key\nfrom origin import *\nprint(key)\n",
        "entry.py":"import consumer\n",
    }
CASES["mixed_same_key_guard"]={
    "initial.py":"value=4\n",
    "origin.py":"key=11\nabsent:int\n",
    "other.py":"key=12\n",
    "entry.py":"from initial import value as key\nfrom origin import *\nfrom other import *\nprint(key)\n",
}

# 旧 callable guard 不移除。另一个实际普通接收方没有函数、可观察清除后重试。
CASES["retry_safe"]=dict(CASES["failure_retry"])
CASES["retry_safe"]["consumer.py"]="import initial as provider\nprint('before',provider.label)\nfrom origin import *\nprint('after',provider.label)\n"
CASES["retry_safe"]["entry.py"]="import sys,journal\ntry: import consumer\nexcept ValueError: print('failed',journal.attempt,'origin' in sys.modules,'consumer' in sys.modules)\nimport consumer\nprint('retried',journal.attempt,consumer.provider.label)\n"

CASES["multi_live"]={"initial.py":"value=['old']\n","left.py":"key=None\nghost:int\n","right.py":"if True:\n key=17\nelse:\n key=18\n","entry.py":"from initial import value as key\ndef current(): return key\nold=key\nprint('before',current() is old,old)\nfrom left import *\nprint('first',current() is None,old)\nfrom right import *\nprint('second',current())\nimport left\nleft.key=0\nfrom left import *\nprint('third',current(),left.key,old)\n"}

CONDITIONAL_DEF_CASES={
  "conditional_after": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\nflag=True\nfrom origin import *\nprint('star',key)\nif flag:\n def key(): return 23\nprint('conditional',key())\n"
  },
  "conditional_before": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\nflag=True\nif flag:\n def key(): return 23\nprint('conditional',key())\nfrom origin import *\nprint('star',key)\n"
  },
  "conditional_untaken": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\nfrom origin import *\nif False:\n def key(): return 23\nprint('star',key)\n"
  },
  "conditional_only": {
    "initial.py": "value=4\n",
    "entry.py": "from initial import value as key\nflag=True\nif flag:\n def key(): return 23\nprint('conditional',key())\n"
  },
  "nested_local": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\ndef local():\n def key(): return 23\n return key()\nprint('local',local(),key)\nfrom origin import *\nprint('star',key,local())\n"
  },
  "simple_flow": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\nprint('before',key)\nfrom origin import *\nprint('after',key)\n"
  }
}
CASES.update(CONDITIONAL_DEF_CASES)
