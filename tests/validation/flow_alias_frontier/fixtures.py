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
