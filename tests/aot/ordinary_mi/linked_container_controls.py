"""真实普通链接类域值捕获的旧行为与明确未证对象边界。"""
CASES = {
    "scalar": {
        "files": {
            "initial.py": "value='ordinary'\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nold=initial.value\nprint(\"identity\",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)\nprint(\"mro\",Child().path(),Child().peer())\nprint(\"data\",old)\ninitial.value=\"new\"\nprint(\"rebind\",Pair.captured,Child.alias,initial.value)\nPair.captured=\"replacement\"\nprint(\"class-write\",Child.captured,Child.alias)\n"
        },
        "expect": "pass"
    },
    "direct_user": {
        "files": {
            "initial.py": "class Token:\n    def __init__(self,label):\n        self.label=label\ntoken=Token(\"token\")\nvalue=token\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nold=initial.value\nprint(\"identity\",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)\nprint(\"mro\",Child().path(),Child().peer())\nprint(\"user\",Child.captured is initial.token,Child.captured.label)\n"
        },
        "expect": "refuse"
    },
    "direct_descriptor": {
        "files": {
            "initial.py": "class Token:\n    def __init__(self):\n        self.calls=0\n    def __get__(self,instance,owner):\n        self.calls+=1\n        return \"bound\"\ntoken=Token()\nvalue=token\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nprint(\"descriptor\",Child.captured,Child().captured,initial.token.calls)\n"
        },
        "expect": "refuse"
    },
    "list_subclass": {
        "files": {
            "initial.py": "class Fancy(list):\n    def label(self): return \"subclass\"\nvalue=Fancy([1,2])\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nold=initial.value\nprint(\"identity\",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)\nprint(\"mro\",Child().path(),Child().peer())\nprint(\"subclass\",Child.captured.label(),Child.captured[0])\n"
        },
        "expect": "refuse"
    },
    "namedtuple": {
        "files": {
            "initial.py": "from collections import namedtuple\nPairValue=namedtuple(\"PairValue\",\"x y\")\nvalue=PairValue(1,2)\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nold=initial.value\nprint(\"identity\",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)\nprint(\"mro\",Child().path(),Child().peer())\nprint(\"namedtuple\",Child.captured.x,Child.captured[1])\n"
        },
        "expect": "refuse"
    },
    "native_special": {
        "files": {
            "initial.py": "from io import BytesIO\nvalue=BytesIO(b\"abc\")\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nold=initial.value\nprint(\"identity\",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)\nprint(\"mro\",Child().path(),Child().peer())\nprint(\"special\",Child.captured.read())\n"
        },
        "expect": "refuse"
    },
    "dict_subclass": {
        "files": {
            "initial.py": "class Fancy(dict):\n    def label(self): return 'subclass'\nvalue=Fancy({'x':1})\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nold=initial.value\nprint(\"identity\",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)\nprint(\"mro\",Child().path(),Child().peer())\nprint(\"subclass\",Child.captured.label(),Child.captured[\"x\"])\n"
        },
        "expect": "refuse"
    },
    "same_name_instance": {
        "expect": "refuse",
        "files": {
            "initial.py": "class list:\n    def label(self): return \"homonym\"\nvalue=list()\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nold=initial.value\nprint(\"identity\",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)\nprint(\"mro\",Child().path(),Child().peer())\nprint(\"ordinary\",Child.captured.label(),type(Child.captured) is initial.list)\n"
        }
    },
    "same_name_type": {
        "expect": "refuse",
        "files": {
            "initial.py": "class list:\n    pass\nvalue=list\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nold=initial.value\nprint(\"identity\",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)\nprint(\"mro\",Child().path(),Child().peer())\nprint(\"ordinary\",Child.captured is initial.list,Child.alias is initial.list)\n"
        }
    },
    "url_result": {
        "expect": "refuse",
        "files": {
            "initial.py": "from urllib.parse import urlparse\nvalue=urlparse(\"https://example.com/path\")\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nold=initial.value\nprint(\"identity\",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)\nprint(\"mro\",Child().path(),Child().peer())\nprint(\"url\",Child.captured.scheme,Child.captured.netloc,Child.captured[2])\n"
        }
    },
    "builtin_root": {
        "expect": "pass",
        "files": {
            "initial.py": "value=list\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nold=initial.value\nprint(\"identity\",Pair.captured is old,Pair.alias is old,Child.captured is old,Child().shared() is old)\nprint(\"mro\",Child().path(),Child().peer())\nprint(\"root\",Child.captured is list,Child.alias is list,Child().shared() is list)\n"
        }
    },
    "missing_binding": {
        "expect": "diagnostic",
        "files": {
            "initial.py": "other=['not value']\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "try:\n    from use import Pair\nexcept ImportError:\n    print(\"missing import\")\n"
        }
    },
    "public_rebind": {
        "expect": "public_refuse",
        "files": {
            "initial.py": "class Fake:\n    pass\nvalue=[\"real\"]\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key,Fake\nfrom shapes import Root,Peer\nimport builtins\nsaved_type=type(key)\nbuiltins.list=Fake\nprint(\"shadow\",builtins.list is Fake,type(key) is saved_type)\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n\nprint(\"capture\",Pair.captured is key,builtins.list is Fake)\nbuiltins.list=saved_type\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nimport builtins\nprint(\"post\",Pair.captured is initial.value,Child.alias is initial.value,builtins.list is type(initial.value))\n"
        }
    },
    "carrier_mutation": {
        "expect": "mutation",
        "files": {
            "entry.py": "class Alternative:\n    pass\ncount=0\ndef get(self,instance,owner):\n    global count\n    count+=1\n    return \"bound\"\nfor value, expected in [([],list),({},dict),((1,),tuple),(set([1]),set),(frozenset([1]),frozenset)]:\n    print(\"type\",type(value) is expected,value.__class__ is expected)\n    try:\n        value.__class__=Alternative\n        print(\"class accepted\")\n    except (AttributeError,TypeError,NotImplementedError) as e:\n        print(\"class refused\",type(e).__name__)\n    try:\n        expected.__get__=get\n        print(\"protocol accepted\")\n    except (AttributeError,TypeError,NotImplementedError) as e:\n        print(\"protocol refused\",type(e).__name__)\n    print(\"unchanged\",type(value) is expected,not hasattr(expected,\"__get__\"),count)\n"
        }
    },
    "carrier_mutation_linked": {
        "expect": "mutation_linked",
        "files": {
            "initial.py": "value=['capture']\n",
            "shapes.py": "class Root:\n    def path(self): return \"root\"\nclass Peer:\n    def peer(self): return \"peer\"\n",
            "use.py": "from initial import value as key\nfrom shapes import Root,Peer\nclass Pair(Root,Peer):\n    captured = key\n    alias = captured\n    def shared(self):\n        return self.alias\nclass Child(Pair): pass\n",
            "entry.py": "import initial\nfrom use import Pair,Child\nprint(\"linked\",Pair.captured is initial.value,Child.alias is initial.value,Child().shared() is initial.value)\nclass Alternative:\n    pass\ncount=0\ndef get(self,instance,owner):\n    global count\n    count+=1\n    return \"bound\"\nfor value, expected in [([],list),({},dict),((1,),tuple),(set([1]),set),(frozenset([1]),frozenset)]:\n    print(\"type\",type(value) is expected,value.__class__ is expected)\n    try:\n        value.__class__=Alternative\n        print(\"class accepted\")\n    except (AttributeError,TypeError,NotImplementedError) as e:\n        print(\"class refused\",type(e).__name__)\n    try:\n        expected.__get__=get\n        print(\"protocol accepted\")\n    except (AttributeError,TypeError,NotImplementedError) as e:\n        print(\"protocol refused\",type(e).__name__)\n    print(\"unchanged\",type(value) is expected,not hasattr(expected,\"__get__\"),count)\n"
        }
    }
}

def graph(case):
    """Exact files from the physical gate (include .py suffixes)."""
    return dict(CASES[case]["files"])
