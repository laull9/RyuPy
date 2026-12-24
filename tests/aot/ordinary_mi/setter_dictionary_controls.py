"""真实 setter/helper 及独立混合字典布局限制；不把显式保护拒绝计作CP等价。"""
CASES = {
    "descriptor_hard_dag": {
        "files": {
            "shapes.py": "class Setter:\n    def __set__(self, instance, value):\n        instance.stored = value\n\nclass Root:\n    field = Setter()\n    alias = field\n\nclass Left(Root):\n    def order(self):\n        return \"left\"\nclass Right(Root):\n    def order(self):\n        return \"right\"\nclass Join(Left, Right):\n    pass\n",
            "entry.py": "from shapes import Root, Left, Right, Join\n\nx = Join()\nprint(\"descriptor\", Join.field is Root.field, Root.field is Root.alias)\nx.field = 12\nprint(\"first\", x.stored)\nx.alias = 34\nprint(\"alias\", x.stored)\n"
        },
        "expect": "static_refusal"
    },
    "setter_effect_ctor": {
        "files": {
            "shapes.py": "from functools import cached_property\ncalls=0\nclass Invalidator:\n    def __init__(self):\n        global calls\n        calls+=1\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root):\n    def order(self): return \"left\"\nclass Right(Root):\n    def order(self): return \"right\"\nclass Join(Left,Right): pass\n",
            "entry.py": "from shapes import Root,Join,calls\na=Join()\nprint(\"created\",calls,Root.field is Root.alias,Root.field is not Root.other,a.summary)\n"
        },
        "expect": "static_refusal"
    },
    "setter_shadow": {
        "files": {
            "shapes.py": "from functools import cached_property\nclass Invalidator:\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\nclass Decoy:\n    def __set__(self, receiver, value):\n        receiver.__dict__[\"raw\"]=value+100\nInvalidator=Decoy\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root):\n    def order(self): return \"left\"\nclass Right(Root):\n    def order(self): return \"right\"\nclass Join(Left,Right): pass\n",
            "entry.py": "from shapes import Root,Join,Decoy\na=Join()\nprint(\"shadow\",type(Root.field) is Decoy,a.raw,Root.field is Root.alias)\n"
        },
        "expect": "static_refusal"
    },
    "setter_unknown": {
        "files": {
            "shapes.py": "from functools import cached_property\nclass Invalidator:\n    def __get__(self, instance, owner):\n        return \"bound\"\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root):\n    def order(self): return \"left\"\nclass Right(Root):\n    def order(self): return \"right\"\nclass Join(Left,Right): pass\n",
            "entry.py": "from shapes import Root,Join\na=Join()\nprint(\"unknown\",Root.field,a.field,a.summary)\n"
        },
        "expect": "static_refusal"
    },
    "setter_slots": {
        "files": {
            "shapes.py": "from functools import cached_property\nclass Invalidator:\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\nclass Root:\n    __slots__=()\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root):\n    def order(self): return \"left\"\nclass Right(Root):\n    def order(self): return \"right\"\nclass Join(Left,Right): pass\n",
            "entry.py": "from shapes import Root,Join\n\na=Join()\nb=Join(9)\nfirst=a.summary\nsaved=a.read\nmapping=a.__dict__\nprint(\"descriptor\",Root.field is Root.alias,Root.field is not Root.other,Join.alias is Root.field,a.field is Root.field)\nprint(\"cache\",first,saved() is first, mapping[\"summary\"] is first,b.summary,b.__dict__ is not mapping)\na.alias=5\nprint(\"invalidated\",\"summary\" not in mapping,mapping[\"raw\"],saved(),a.calls)\ntry:\n    a.field=\"bad\"\nexcept ValueError as e:\n    print(\"error\",str(e),mapping[\"raw\"],saved(),a.calls)\nmapping[\"raw\"]=44\nprint(\"direct\",a.summary,mapping[\"raw\"])\ndel a.summary\nprint(\"recreated\",saved(),mapping[\"summary\"] is a.summary)\na.other=7\nprint(\"other\",\"summary\" not in mapping,a.summary,b.summary)\n"
        },
        "expect": "static_refusal"
    },
    "native_helper_base": {
        "expect": "static_refusal",
        "files": {
            "shapes.py": "from functools import cached_property\nclass Invalidator(list):\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root):\n    def order(self): return \"left\"\nclass Right(Root):\n    def order(self): return \"right\"\nclass Join(Left,Right): pass\n",
            "entry.py": "from shapes import Root,Left,Right,Join\n\na=Join()\nb=Join(9)\nfirst=a.summary\nsaved=a.read\nmapping=a.__dict__\nprint(\"descriptor\",Root.field is Root.alias,Root.field is not Root.other,Join.alias is Root.field,a.field is Root.field)\nprint(\"cache\",first,saved() is first, mapping[\"summary\"] is first,b.summary,b.__dict__ is not mapping)\na.alias=5\nprint(\"invalidated\",\"summary\" not in mapping,mapping[\"raw\"],saved(),a.calls)\ntry:\n    a.field=\"bad\"\nexcept ValueError as e:\n    print(\"error\",str(e),mapping[\"raw\"],saved(),a.calls)\nmapping[\"raw\"]=44\nprint(\"direct\",a.summary,mapping[\"raw\"])\ndel a.summary\nprint(\"recreated\",saved(),mapping[\"summary\"] is a.summary)\na.other=7\nprint(\"other\",\"summary\" not in mapping,a.summary,b.summary)\n"
        }
    },
    "external_helper": {
        "expect": "static_refusal",
        "files": {
            "helper.py": "class Invalidator:\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\n",
            "shapes.py": "from functools import cached_property\nfrom helper import Invalidator\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root):\n    def order(self): return \"left\"\nclass Right(Root):\n    def order(self): return \"right\"\nclass Join(Left,Right): pass\n",
            "entry.py": "from shapes import Root,Left,Right,Join\n\na=Join()\nb=Join(9)\nfirst=a.summary\nsaved=a.read\nmapping=a.__dict__\nprint(\"descriptor\",Root.field is Root.alias,Root.field is not Root.other,Join.alias is Root.field,a.field is Root.field)\nprint(\"cache\",first,saved() is first, mapping[\"summary\"] is first,b.summary,b.__dict__ is not mapping)\na.alias=5\nprint(\"invalidated\",\"summary\" not in mapping,mapping[\"raw\"],saved(),a.calls)\ntry:\n    a.field=\"bad\"\nexcept ValueError as e:\n    print(\"error\",str(e),mapping[\"raw\"],saved(),a.calls)\nmapping[\"raw\"]=44\nprint(\"direct\",a.summary,mapping[\"raw\"])\ndel a.summary\nprint(\"recreated\",saved(),mapping[\"summary\"] is a.summary)\na.other=7\nprint(\"other\",\"summary\" not in mapping,a.summary,b.summary)\n"
        }
    },
    "setter_reflected": {
        "files": {
            "shapes.py": "from functools import cached_property\nclass Invalidator:\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Reflected:\n    def mapping(self): return self.__dict__\nclass Join(Root,Reflected): pass\n",
            "entry.py": "from shapes import Root,Join\na=Join()\nprint(\"same dict\",a.mapping() is a.__dict__,a.summary,Root.field is Root.alias)\na.field=8\nprint(\"recomputed\",a.summary,a.mapping()[\"summary\"] is a.summary)\n"
        },
        "expect": "layout_refusal"
    },
    "mixed_late": {
        "expect": "late_boundary",
        "files": {
            "entry.py": "from functools import cached_property\nclass Invalidator:\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root): pass\nclass Right(Root): pass\nclass Child(Left,Right): pass\na=Child()\nmapping=a.__dict__\nsaved=a.read\nbefore=a.summary\ncached=Root.summary\nprint(\"before\",before,saved() is before)\ndef replacement(self, receiver, value):\n    mapping=receiver.__dict__\n    mapping[\"raw\"]=value+100\n    if \"summary\" in mapping:\n        del mapping[\"summary\"]\nInvalidator.__set__=replacement\na.alias=3\nprint(\"rebound\",a.summary,Root.field is Root.alias)\ndef getter(self, instance, owner):\n    return \"unsafe\"\ndef read(x):\n    return x.summary\ndef invoke(x):\n    return x.read()\ndef write(x):\n    x.field=4\n    return x.raw\nfor i in range(3):\n    read(a)\n    invoke(a)\nInvalidator.__get__=getter\nfor op in [lambda:read(a),lambda:invoke(a),saved,lambda:write(a),lambda:Child(),lambda:a.field,lambda:cached.__get__(a,Child)]:\n    try:\n        op()\n        print(\"accepted\")\n    except NotImplementedError:\n        print(\"guarded\")\ndel Invalidator.__get__\nprint(\"restored\",a.read(),Root.field is Root.alias,a.__dict__ is mapping,Child().summary)\n"
        },
        "late_expected": "before [2, 1] True\nrebound [103, 2] True\nguarded\nguarded\nguarded\nguarded\nguarded\nguarded\nguarded\nrestored [103, 2] True True [102, 1]\n"
    },
    "mixed_parent_late": {
        "expect": "late_boundary",
        "late_expected": "before [2, 1] True\nguarded\nguarded\nguarded\nguarded\nguarded\nguarded\nguarded\nrestored [2, 1] True True [2, 1]\n",
        "files": {
            "entry.py": "from functools import cached_property\nclass Invalidator:\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Side: pass\nclass Both(Root,Side): pass\na=Both()\nsaved=a.read\ncached=Root.summary\nmapping=a.__dict__\nfirst=a.summary\ndef read(obj): return obj.summary\ndef invoke(obj): return obj.read()\ndef write(obj): obj.alias=9\nfor i in range(3):\n    read(a)\n    invoke(a)\nprint(\"before\",first,saved() is first)\nSide.__slots__=()\nfor op in [lambda:read(a),lambda:invoke(a),saved,lambda:write(a),lambda:Both(),lambda:cached.__get__(a,Both),lambda:a.field]:\n    try:\n        op()\n        print(\"accepted\")\n    except NotImplementedError:\n        print(\"guarded\")\ndel Side.__slots__\nprint(\"restored\",saved(),Root.field is Root.alias,a.__dict__ is mapping,Both().summary)\n"
        }
    },
    "cold_hook": {
        "expect": "runtime_refusal",
        "files": {
            "shapes.py": "from functools import cached_property\nclass Invalidator:\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\ndef extra(self, instance, owner): return 'hook'\nInvalidator.__get__=extra\nprint('pre-constructor-hook')\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root):\n    def order(self): return \"left\"\nclass Right(Root):\n    def order(self): return \"right\"\nclass Join(Left,Right): pass\n",
            "entry.py": "from shapes import Root,Join\nprint(\"made\",Root.field,Join().summary)\n"
        },
        "marker": "pre-constructor-hook"
    },
    "cold_ctor": {
        "expect": "runtime_refusal",
        "marker": "pre-constructor-init",
        "files": {
            "shapes.py": "from functools import cached_property\nclass Invalidator:\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\ndef extra_init(self): print('UNSUPPORTED_INIT_EXECUTED')\nInvalidator.__init__=extra_init\nprint('pre-constructor-init')\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root):\n    def order(self): return \"left\"\nclass Right(Root):\n    def order(self): return \"right\"\nclass Join(Left,Right): pass\n",
            "entry.py": "from shapes import Root,Join\nprint('made',Join().summary)\n"
        }
    },
    "external_rebind": {
        "expect": "runtime_refusal",
        "files": {
            "shapes.py": "from functools import cached_property\nclass Invalidator:\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\nimport mutator\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root):\n    def order(self): return \"left\"\nclass Right(Root):\n    def order(self): return \"right\"\nclass Join(Left,Right): pass\n",
            "mutator.py": "import shapes\nfrom alternate import Invalidator as Replacement\nprint(\"before\",shapes.Invalidator is Replacement)\nshapes.Invalidator=Replacement\nprint(\"after\",shapes.Invalidator is Replacement)\n",
            "alternate.py": "class Invalidator:\n    def __set__(self,receiver,value):\n        receiver.__dict__[\"raw\"]=value+100\n",
            "entry.py": "from shapes import Root,Join\nfrom alternate import Invalidator\nprint(\"actual\",type(Root.field) is Invalidator,Join().summary)\n"
        },
        "marker": "after True"
    },
    "failed_generation": {
        "expect": "prior_retry_guard",
        "marker": "old reinstalled True",
        "files": {
            "shapes.py": "import ledger\nfrom functools import cached_property\nclass Invalidator:\n    def __set__(self, receiver, value):\n        if value == \"bad\":\n            raise ValueError(\"invalid\")\n        mapping = receiver.__dict__\n        mapping[\"raw\"] = value\n        if \"summary\" in mapping:\n            del mapping[\"summary\"]\n\nledger.reinstall()\nclass Root:\n    field = Invalidator()\n    alias = field\n    other = Invalidator()\n    def __init__(self, initial=2):\n        self.calls = 0\n        self.field = initial\n    @cached_property\n    def summary(self):\n        self.calls += 1\n        return [self.raw, self.calls]\n    def read(self):\n        return self.summary\n\nclass Left(Root):\n    def order(self): return \"left\"\nclass Right(Root):\n    def order(self): return \"right\"\nclass Join(Left,Right): pass\nledger.finish(Invalidator)\n",
            "ledger.py": "old=None\ndef reinstall():\n    if old is not None:\n        import shapes\n        shapes.Invalidator=old\n        print(\"old reinstalled\",shapes.Invalidator is old)\ndef finish(helper):\n    global old\n    if old is None:\n        old=helper\n        raise ValueError(\"first\")\n",
            "entry.py": "try:\n    import shapes\nexcept ValueError:\n    print(\"old generation failed\")\nimport shapes\nimport ledger\nprint(\"current source\",shapes.Invalidator is ledger.old,shapes.Join().summary)\n"
        }
    }
}


def graph(case):
    return dict(CASES[case]["files"])
