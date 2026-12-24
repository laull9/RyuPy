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

# Keep only previously established representative physical controls; new cross-domain evidence follows.
CASES={name:CASES[name] for name in ["multi_live","retry_safe","nested_local","old_hidden_alias","old_static_sibling","failure_retry","conditional_after","conditional_before","conditional_untaken","dataclass_guard","exception_guard","mixed_same_key_guard"]}
NEW_CASES={
  "relative_alias": {
    "p/__init__.py": "",
    "p/initial.py": "key=['old']\n",
    "p/origin.py": "key=11\nabsent:int\n",
    "p/consumer.py": "from .initial import key\nsaved=key\nprint('before',key)\nfrom .origin import *\nprint('after',key,saved)\n",
    "entry.py": "import p.consumer\nprint('identity',p.consumer.key,p.consumer.saved,hasattr(p.consumer,'absent'))\n"
  },
  "absolute_fromlist_alias": {
    "p/__init__.py": "first=['original']\n",
    "p/switch.py": "import p\np.first=['child changed']\nprint('child ran')\n",
    "p/origin.py": "key=0\nabsent:int\n",
    "entry.py": "from p import first as key,switch\nimport p\nsaved=key\nprint('prepared',key,switch is p.switch,key is p.first)\nfrom p.origin import *\nprint('star',key,saved,p.first is saved)\n"
  },
  "owner_independent": {
    "entry.py": "from plugin import expose\nimport plugin\nfrom typed import bump\none=expose()\ntwo=plugin.register(\"audit\")\nprint(\"events\",one(\"open\"),one(\"tick\"),two(\"open\"),bump(41))\nprint(\"owners\",expose.__globals__ is plugin.namespace,one.__globals__ is two.__globals__,two.__globals__ is plugin.__dict__)\none.__globals__[\"version\"]=\"changed\"\nprint(\"live\",one(\"done\"),two(\"done\"))\n\nfrom initial import value as key\nsaved=key\nfrom origin import *\nprint('alias',key,saved)\n",
    "plugin.py": "import ledger\nfrom functools import update_wrapper\nversion=\"staged\" if ledger.epoch==0 else \"active\"\ndef canonical(event): return event\ndef register(prefix):\n    state={\"count\":0}\n    def dispatch(event):\n        state[\"count\"]=state[\"count\"]+1\n        return version,prefix,event,state[\"count\"]\n    return update_wrapper(dispatch,canonical)\ncallback=register(\"orders\")\ndef expose(): return callback\nnamespace=globals()\n",
    "ledger.py": "epoch=0\nsaved=None\ndef handshake():\n    global epoch\n    epoch=epoch+1\n    if epoch==1:\n        raise ValueError(\"transient plugin registration\")\n",
    "typed.py": "def bump(value:int)->int:\n    return value+1\n",
    "initial.py": "value=['old']\n",
    "origin.py": "key=11\nabsent:int\n"
  },
  "owner_receiver_guard": {
    "entry.py": "from plugin import expose\nimport plugin\nfrom typed import bump\none=expose()\ntwo=plugin.register(\"audit\")\nprint(\"events\",one(\"open\"),one(\"tick\"),two(\"open\"),bump(41))\nprint(\"owners\",expose.__globals__ is plugin.namespace,one.__globals__ is two.__globals__,two.__globals__ is plugin.__dict__)\none.__globals__[\"version\"]=\"changed\"\nprint(\"live\",one(\"done\"),two(\"done\"))\n\nprint('alias',plugin.key)\n",
    "plugin.py": "import ledger\nfrom functools import update_wrapper\nversion=\"staged\" if ledger.epoch==0 else \"active\"\ndef canonical(event): return event\ndef register(prefix):\n    state={\"count\":0}\n    def dispatch(event):\n        state[\"count\"]=state[\"count\"]+1\n        return version,prefix,event,state[\"count\"]\n    return update_wrapper(dispatch,canonical)\ncallback=register(\"orders\")\ndef expose(): return callback\nnamespace=globals()\n\nfrom initial import value as key\nfrom origin import *\n",
    "ledger.py": "epoch=0\nsaved=None\ndef handshake():\n    global epoch\n    epoch=epoch+1\n    if epoch==1:\n        raise ValueError(\"transient plugin registration\")\n",
    "typed.py": "def bump(value:int)->int:\n    return value+1\n",
    "initial.py": "value=['old']\n",
    "origin.py": "key=11\nabsent:int\n"
  },
  "conditional_class_guard": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\nfrom origin import *\nif False:\n class key: pass\nprint(key)\n"
  },
  "implicit_write_guard": {
    "initial.py": "value=4\n",
    "origin.py": "key=11\nabsent:int\n",
    "entry.py": "from initial import value as key\nif False:\n (key:=8)\nfrom origin import *\nprint(key)\n"
  },
  "qualified_static_guard": {
    "shapes.py": "class Root:\n    def pick(self): return 'root'\nclass Peer: pass\n",
    "origin.py": "bank=7\nabsent:int\n",
    "entry.py": "import shapes as bank\nfrom shapes import Peer\nclass Pair(bank.Root,Peer): pass\nfrom origin import *\nprint(Pair().pick(),bank)\n"
  },
  "descriptor_guard": {
    "shapes.py": "class Root: pass\nclass Peer: pass\n",
    "origin.py": "memo=7\nabsent:int\n",
    "entry.py": "from shapes import Root,Peer\nfrom functools import cached_property as memo\nclass Pair(Root,Peer):\n @memo\n def answer(self): return 13\nfrom origin import *\nprint(Pair().answer,memo)\n"
  },
  "linked_value_control": {
    "shapes.py": "class Root:\n def pick(self): return 'root'\nclass Peer: pass\n",
    "initial.py": "value=['old']\n",
    "use.py": "from shapes import Root,Peer\nfrom initial import value as key\nclass Pair(Root,Peer):\n captured=key\n",
    "entry.py": "import use\nprint(use.Pair().pick(),use.Pair.captured,use.key)\n"
  },
  "linked_value_guard": {
    "shapes.py": "class Root:\n def pick(self): return 'root'\nclass Peer: pass\n",
    "initial.py": "value=['old']\n",
    "use.py": "from shapes import Root,Peer\nfrom initial import value as key\nclass Pair(Root,Peer):\n captured=key\nfrom origin import *\n",
    "entry.py": "import use\nprint(use.Pair().pick(),use.Pair.captured,use.key)\n",
    "origin.py": "key=11\nabsent:int\n"
  },
  "package_receiver_guard": {
    "p/__init__.py": "from .initial import value as key\nprint('before',key)\nfrom .leaf import *\nprint('after',key)\n",
    "p/initial.py": "value=['old']\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "entry.py": "import p\nprint('result',p.key,hasattr(p,'absent'))\n"
  }
}
CASES.update(NEW_CASES)
SOURCE_REFS={
  "owner_independent": {
    "entry.py": [
      "tests/cases/native_nested_direct_owner/entry.py",
      "a259d0857b5c46cb010215bf70aca70489d9fc58",
      "prefix"
    ],
    "plugin.py": [
      "tests/cases/native_nested_direct_owner/plugin.py",
      "aa3d68d3851ae9f0e2dc0f029b3d9c5ce2fa05d8"
    ],
    "ledger.py": [
      "tests/cases/native_nested_direct_owner/ledger.py",
      "7ebb100fdb64e02bb419f5703c071ec3955db3ca"
    ],
    "typed.py": [
      "tests/cases/native_nested_direct_owner/typed.py",
      "29308d8932a0ff1d304c289ce722180c4ebff7a0"
    ]
  },
  "owner_receiver_guard": {
    "entry.py": [
      "tests/cases/native_nested_direct_owner/entry.py",
      "a259d0857b5c46cb010215bf70aca70489d9fc58",
      "prefix"
    ],
    "plugin.py": [
      "tests/cases/native_nested_direct_owner/plugin.py",
      "aa3d68d3851ae9f0e2dc0f029b3d9c5ce2fa05d8",
      "prefix"
    ],
    "ledger.py": [
      "tests/cases/native_nested_direct_owner/ledger.py",
      "7ebb100fdb64e02bb419f5703c071ec3955db3ca"
    ],
    "typed.py": [
      "tests/cases/native_nested_direct_owner/typed.py",
      "29308d8932a0ff1d304c289ce722180c4ebff7a0"
    ]
  }
}
