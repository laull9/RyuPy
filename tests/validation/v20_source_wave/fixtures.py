"""Exact old source controls and new generic cross-domain graphs."""
# Original package graphs: 4968293657e7e3596121daf367944d2f95ccb92e tests/validation/package_flow_receiver_frontier/fixtures.py blob c11ba0c1714fda3f21476421a534c250e28bbdbd
CASES = {
  "ordered": {
    "entry.py": "from origin import *\nimport origin as source\nprint(events,held,first,only)\nprint(list(source.__annotations__),source.__annotations__['held'] is str,hasattr(source,'absent'))\ntry: print(absent)\nexcept NameError: print('absent')\n",
    "origin.py": "events=[]\ndef _note(label,value):\n    events.append(label)\n    return value\nheld=7\nheld: _note('held',str)\nonly: _note('only',int)\nfirst: _note('first annotation',int)=_note('first rhs',3)\nonly=9\nabsent: _note('absent',float)\n"
  },
  "retry": {
    "entry.py": "import sys,journal\ntry: import consumer\nexcept ValueError: print('failed', 'origin' in sys.modules,'consumer' in sys.modules,journal.marks)\nimport consumer,origin\nprint('retried',consumer.value,consumer.final,hasattr(consumer,'withheld'),list(origin.__annotations__),journal.marks)\n",
    "consumer.py": "from origin import *\n",
    "journal.py": "attempts=0\nmarks=[]\n",
    "origin.py": "import journal\njournal.attempts=journal.attempts+1\ndef _record(tag,value):\n    journal.marks.append((journal.attempts,tag))\n    return value\nvalue: _record('annotation',int)=_record('rhs',journal.attempts)\nwithheld: int\ndef _fail():\n    if journal.attempts==1:\n        raise ValueError('failed initialization')\n_fail()\nfinal=9\n"
  },
  "search_path": {
    "entry.py": "import haven,sys\nhaven.__path__.clear()\nfirst=unit='sentinel'\ntry:\n from haven import token as first, unit as unit\nexcept ImportError:\n print('absent',first,unit,'haven.unit' in sys.modules)\nelse:\n print('loaded',first,unit is sys.modules['haven.unit'])\n\nfrom annleaf import *\nprint('unrelated annotation',datum)\n",
    "haven/__init__.py": "token=7\n",
    "haven/unit.py": "value=3\n",
    "annleaf.py": "datum:int=5\nabsent:int\n"
  },
  "eager_mapping": {
    "entry.py": "# Python 按实际映射存储注解，不因标注类型强制转换右值。\nbefore = __annotations__\nold: int\nclass Binder:\n    def __init__(self):\n        self.keys = []\n    def __setitem__(self, key, value):\n        self.keys.append((key, value is str))\n\nbinder = Binder()\n__annotations__ = binder\nb: str = 7\nprint(list(before), b, binder.keys, __annotations__ is binder)\n__annotations__ = []\ntry:\n    d: int = 8\nexcept TypeError:\n    print(\"bad map\", d)\n__annotations__ = {}\ne: float\nprint(__annotations__[\"e\"] is float)\ntry:\n    print(e)\nexcept NameError:\n    print(\"unbound\")\ndef replace():\n    global __annotations__\n    __annotations__ = {}\n    return int\nf: replace() = 9\nprint(list(__annotations__), f)\n"
  },
  "multi_mode": {
    "fixtures/__init__.py": "# Phase 2 多文件测试的辅助包；测试发现器不单独运行此目录。\n",
    "fixtures/star_hidden_mixed/__init__.py": "",
    "fixtures/star_hidden_mixed/old.py": "if True:\n    ordinary = 3\nelse:\n    ordinary = 4\n",
    "fixtures/star_hidden_mixed/state.py": "__state__ = 8\n__discard__ = None\ndel __discard__\n\n\ndef _choose():\n    print(\"choose state\")\n    return False\n\n\nif _choose():\n    payload = [1]\n    __state__ = 10\nelse:\n    payload = [2]\n    __state__ = 11\n\n\ndef advance():\n    global __state__\n    __state__ += 1\n    return __state__\n",
    "fixtures/star_hidden_mixed/relay.py": "before = 0\nfrom .old import *\nfrom .state import *\nafter = payload\n",
    "entry.py": "# 新旧真实来源混合，旧来源无关的私有模块键修改不继承新协议守卫。\nimport fixtures.star_hidden_mixed.old as old\nold.__dir__ = lambda: []\nfrom fixtures.star_hidden_mixed.relay import *\nimport fixtures.star_hidden_mixed.relay as relay\nimport fixtures.star_hidden_mixed.state as state\n\nprint(before, ordinary, payload, after is payload, advance(), hasattr(relay, \"__state__\"))\nprint(state.__state__, hasattr(state, \"__discard__\"), old.ordinary)\n\nfrom annleaf import *\nfrom static_leaf import *\nprint('annotation/static', datum,val)\n",
    "annleaf.py": "datum:int=5\nabsent:int\n",
    "static_leaf.py": "val: int=1\n"
  },
  "no_overlap_control": {
    "p/__init__.py": "from .leaf import *\nprint('scope',__package__=='p')\n",
    "p/leaf.py": "token=11\nabsent:int\n",
    "entry.py": "import p,sys\nprint(p.token,p.leaf is sys.modules['p.leaf'],hasattr(p,'absent'))\n"
  },
  "metadata_plain": {
    "p/__init__.py": "from .child import value as key\nprint('scope',__package__=='p',len(__path__),__spec__.submodule_search_locations is __path__)\n",
    "p/child.py": "value=9\n",
    "entry.py": "import p,sys\nprint(p.key,p.child is sys.modules['p.child'])\n"
  },
  "plain_receiver": {
    "p/__init__.py": "from .initial import value as key\nprint('before',key)\nfrom .leaf import *\nprint('after',key)\n",
    "p/initial.py": "value=['old']\n",
    "p/leaf.py": "key=11\nabsent:int\n",
    "entry.py": "import p\nprint('result',p.key,hasattr(p,'absent'))\n"
  },
  "relative_relay": {
    "p/__init__.py": "",
    "p/values.py": "marker=['v']\n",
    "p/leaf.py": "payload=13\nabsent:int\n",
    "p/relay.py": "from .values import marker\nfrom .leaf import *\n",
    "entry.py": "from p.relay import *\nimport p.relay\nprint(marker,payload,marker is p.relay.marker,hasattr(p.relay,'absent'))\n"
  },
  "conditional_source": {
    "source.py": "flag=True\nif flag:\n    class _Local:\n        def value(self): return 7\n    result=_Local().value()\nelse:\n    result=8\n",
    "entry.py": "from source import *\nimport source\nprint(flag,result,source._Local().value(),hasattr(source,'_Local'))\n"
  },
  "external_protocol": {
    "origin.py": "value: int=1\nmissing: int\n",
    "entry.py": "import origin\norigin.__annotations__={}\nprint('changed annotation mapping')\nfrom origin import *\nprint(value)\n"
  },
  "reentry": {
    "origin.py": "value: int=1\nmissing: int\nimport mutate\nother=2\n",
    "mutate.py": "import origin\norigin.extra=3\nprint('extra published')\n",
    "entry.py": "from origin import *\nprint(value,other,extra)\n"
  }
}
SOURCE_REFS = {
  "ordered": {
    "entry.py": [
      "tests/cases/annotation_star/ordered/entry.py",
      "679a21c87c6a84f808dffcf832c5418fa61d71ba"
    ],
    "origin.py": [
      "tests/cases/annotation_star/ordered/origin.py",
      "8b4dfcf5836467990d799a56aa66b45e8f4936a2"
    ]
  },
  "retry": {
    "entry.py": [
      "tests/cases/annotation_star/retry/entry.py",
      "22c7dd86a5927de9bc7bfe734c4bd87f8b4fac34"
    ],
    "consumer.py": [
      "tests/cases/annotation_star/retry/consumer.py",
      "1e27fab2fab682a4fece1c89bd661300e0c53dbf"
    ],
    "journal.py": [
      "tests/cases/annotation_star/retry/journal.py",
      "3cbf3ef03957d4ea4c515f0354f33f16cf56ce55"
    ],
    "origin.py": [
      "tests/cases/annotation_star/retry/origin.py",
      "d1eab6f2449a95b3258daacf846ee473ec804c94"
    ]
  },
  "search_path": {
    "entry.py": [
      "tests/fixtures/native_default_fromlist_search_path/entry.py",
      "08a6270eeeb565b86bd422b2215a90a80dee637d",
      "prefix"
    ],
    "haven/__init__.py": [
      "tests/fixtures/native_default_fromlist_search_path/haven/__init__.py",
      "64442028edfc0c447b3196d0c8b144dc56f4de47"
    ],
    "haven/unit.py": [
      "tests/fixtures/native_default_fromlist_search_path/haven/unit.py",
      "5cdcb978b71eb603d936bcfde9b3a7fdb5aed8cb"
    ]
  },
  "eager_mapping": {
    "entry.py": [
      "tests/e2e/phase3/m3_7_eager_module_annotation_mapping.py",
      "3af82f090501b2a3949014d20862bab17bf56ecd"
    ]
  },
  "multi_mode": {
    "fixtures/__init__.py": [
      "tests/e2e/phase2/fixtures/__init__.py",
      "55addaeefd1230f6ce318d3c61bd7baffd700884"
    ],
    "fixtures/star_hidden_mixed/__init__.py": [
      "tests/e2e/phase2/fixtures/star_hidden_mixed/__init__.py",
      "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
    ],
    "fixtures/star_hidden_mixed/old.py": [
      "tests/e2e/phase2/fixtures/star_hidden_mixed/old.py",
      "b164ec89a077f75a1122c4d5f1a6b22eeb5603ad"
    ],
    "fixtures/star_hidden_mixed/state.py": [
      "tests/e2e/phase2/fixtures/star_hidden_mixed/state.py",
      "967a159f3f01c6520a53f9ce677d931053a53c72"
    ],
    "fixtures/star_hidden_mixed/relay.py": [
      "tests/e2e/phase2/fixtures/star_hidden_mixed/relay.py",
      "7e368a45b9e1731010312bbb9c3a8f51d84768fc"
    ],
    "entry.py": [
      "tests/e2e/phase2/m2_7_star_hidden_mixed.py",
      "8a7c2e815d2a68849f76b9593c782acc1ea72130",
      "prefix"
    ]
  }
}
