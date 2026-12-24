"""普通链接缓存字典真实限制；CP 接受的程序不在此冒充全部兼容。"""
CASES = {
    "parent_pollution": {
        "files": {
            "shapes.py": "from functools import cached_property\nclass Plain:\n    def label(self):\n        return \"plain\"\nclass Cache(Plain):\n    @cached_property\n    def value(self):\n        return [\"cache\"]\n    def read(self):\n        return self.value\nclass Other(Plain):\n    pass\nclass Join(Cache, Other):\n    pass\n",
            "entry.py": "from shapes import Plain,Cache,Other,Join\na=Join()\nc=Cache()\nfirst=a.value\nsaved=a.read\ndescriptor=Cache.value\nprint(\"cache\",first,a.value is first,c.value,a.value is not c.value,Join.__mro__==(Join,Cache,Other,Plain,object))\nprint(\"dict\",a.__dict__[\"value\"] is first,c.__dict__[\"value\"] is c.value)\n\ndef read(instance):\n    return instance.value\ndef invoke(instance):\n    return instance.read()\nfor i in range(3):\n    read(a)\n    invoke(a)\nPlain.__slots__=()\nprint(\"parent changed\")\nfor call in [lambda:read(a),lambda:invoke(a),saved,lambda:descriptor.__get__(a,Join),lambda:Join(),lambda:read(c),lambda:descriptor.__get__(c,Cache),lambda:Cache()]:\n    try:\n        call()\n        print(\"accepted\")\n    except NotImplementedError:\n        print(\"guarded\")\ntry:\n    a.value=77\n    print(\"write accepted\")\nexcept NotImplementedError:\n    print(\"write guarded\")\ndel Plain.__slots__\nprint(\"restored\",read(a) is first,saved() is first,descriptor.__get__(a,Join) is first,read(c),Join().value)\n"
        },
        "expect": "pollution"
    },
    "late_protocol": {
        "files": {
            "shapes.py": "from functools import cached_property\n\nclass Root:\n    def __init__(self, fail=False):\n        self.calls = 0\n        self.fail = fail\n    @cached_property\n    def value(self):\n        self.calls += 1\n        if self.fail:\n            self.fail = False\n            raise ValueError(\"retry\")\n        return [self.calls]\n\nclass Left(Root):\n    def order(self):\n        return \"left\"\nclass Right(Root):\n    def order(self):\n        return \"right\"\nclass Join(Left, Right):\n    pass\n",
            "entry.py": "from functools import cached_property\nfrom shapes import Root,Join\na=Join()\nfirst=a.value\ndef other(self):\n    return [\"other\"]\ntry:\n    Root.__slots__=()\n    print(\"slot accepted\")\nexcept NotImplementedError:\n    print(\"slot refused\")\ntry:\n    Root.value=cached_property(other)\n    print(\"late accepted\")\nexcept NotImplementedError:\n    print(\"late refused\")\nprint(\"unchanged\",a.value is first)\n"
        },
        "expect": "late"
    },
    "descriptor_hard_dag": {
        "files": {
            "shapes.py": "class Setter:\n    def __set__(self, instance, value):\n        instance.stored = value\n\nclass Root:\n    field = Setter()\n    alias = field\n\nclass Left(Root):\n    def order(self):\n        return \"left\"\nclass Right(Root):\n    def order(self):\n        return \"right\"\nclass Join(Left, Right):\n    pass\n",
            "entry.py": "from shapes import Root, Left, Right, Join\n\nx = Join()\nprint(\"descriptor\", Join.field is Root.field, Root.field is Root.alias)\nx.field = 12\nprint(\"first\", x.stored)\nx.alias = 34\nprint(\"alias\", x.stored)\n"
        },
        "expect": "static"
    },
    "empty_slots": {
        "files": {
            "shapes.py": "from functools import cached_property\n\nclass Root:\n    __slots__ = ()\n    @cached_property\n    def value(self):\n        return [1]\n\nclass Left(Root):\n    def order(self):\n        return \"left\"\nclass Right(Root):\n    def order(self):\n        return \"right\"\nclass Join(Left, Right):\n    pass\n",
            "entry.py": "from shapes import Root,Join\nx=Join()\nprint(\"cache\",x.value,x.value is x.value)\n"
        },
        "expect": "static"
    },
    "fake_descriptor": {
        "files": {
            "shapes.py": "from functools import cached_property\n\ndef substitute(f): return property(f)\ncached_property=substitute\nclass Root:\n    def __init__(self, fail=False):\n        self.calls = 0\n        self.fail = fail\n    @cached_property\n    def value(self):\n        return [1]\n\nclass Left(Root):\n    def order(self):\n        return \"left\"\nclass Right(Root):\n    def order(self):\n        return \"right\"\nclass Join(Left, Right):\n    pass\n",
            "entry.py": "from shapes import Root,Join\nx=Join()\nprint(\"fake\",x.value,x.value is x.value)\n"
        },
        "expect": "boundary"
    },
    "mixed_reflected": {
        "expect": "boundary",
        "files": {
            "storage_a.py": "from functools import cached_property\nclass Cached:\n    @cached_property\n    def value(self): return [\"cached\"]\n",
            "storage_b.py": "class Reflected:\n    def mapping(self): return self.__dict__\n",
            "join.py": "from storage_a import Cached\nfrom storage_b import Reflected\nclass Join(Cached,Reflected): pass\n",
            "entry.py": "from storage_a import Cached\nfrom storage_b import Reflected\na=Cached()\nb=Reflected()\nb.x=7\nprint(\"before\",a.value,b.mapping()[\"x\"],a.__dict__[\"value\"] is a.value)\nfrom join import Join\nx=Join()\nprint(\"joined\",x.value,x.mapping()[\"value\"] is x.value)\n"
        }
    },
    "homonym_owner": {
        "expect": "boundary",
        "files": {
            "source_root.py": "from functools import cached_property\nclass Root:\n    @cached_property\n    def value(self): return [\"root\"]\n",
            "source_a.py": "from source_root import Root as Base\nclass Arm(Base): pass\n",
            "source_b.py": "from source_root import Root as Base\nclass Peer(Base): pass\n",
            "source_join.py": "from source_a import Arm as First\nfrom source_b import Peer as Second\nclass Join(First,Second): pass\n",
            "decoy.py": "from functools import cached_property\nclass Arm:\n    @cached_property\n    def value(self): return [\"decoy\"]\n",
            "entry.py": "import source_a\nimport decoy\nfrom source_root import Root\nreal=source_a.Arm\nprint(\"before\",real().value,decoy.Arm().value,real is not decoy.Arm)\nsource_a.Arm=decoy.Arm\nfrom source_join import Join\nprint(\"joined\",Join().value,Join.__bases__[0] is decoy.Arm,Join.__bases__[0] is real)\n"
        }
    },
    "homonym_owner_postcapture": {
        "expect": "boundary",
        "files": {
            "source_root.py": "from functools import cached_property\nclass Root:\n    @cached_property\n    def value(self): return [\"root\"]\n",
            "source_a.py": "from source_root import Root as Base\nclass Arm(Base): pass\n",
            "source_b.py": "from source_root import Root as Base\nclass Peer(Base): pass\n",
            "source_join.py": "from source_a import Arm as First\nfrom source_b import Peer as Second\nimport decoy\nprint(\"captured\",First is decoy.Arm,First().value,Second().value)\nclass Join(First,Second): pass\n",
            "decoy.py": "from functools import cached_property\nclass Arm:\n    @cached_property\n    def value(self): return [\"decoy\"]\n",
            "entry.py": "import source_a\nimport decoy\nfrom source_root import Root\nreal=source_a.Arm\nprint(\"before\",real().value,decoy.Arm().value,real is not decoy.Arm)\nsource_a.Arm=decoy.Arm\nprint(\"rewritten\",source_a.Arm is decoy.Arm,source_a.Arm is real)\nfrom source_join import Join\nprint(\"joined\",Join().value,Join.__bases__[0] is decoy.Arm,Join.__bases__[0] is real)\n"
        }
    }
}

def graph(case):
    """Return the exact physical fixture's files, without source normalization."""
    return dict(CASES[case]["files"])
