"""CP 3.9.25 + 3.12.13 exact bytes. Each case MUST run in a separate process."""
EXTRA_CASES = {
    "supcls": "class Parent:\n    pass\n\nclass Child(Parent):\n    pass\n\nclass Alias:\n    __eq__ = object.__eq__\n\nclass Leaf(Alias):\n    pass\n\nb = Child()\nl = Leaf()\nprint('class', super(Child, Child).__eq__ is object.__eq__, super(Parent, Child).__eq__ is object.__eq__)\nprint('alias-class', super(Leaf, Leaf).__eq__ is object.__eq__)\n",
    "supins": "class Parent:\n    pass\n\nclass Child(Parent):\n    pass\n\nclass Alias:\n    __eq__ = object.__eq__\n    same = object.__eq__\n\nclass Leaf(Alias):\n    pass\n\nclass Descriptor:\n    @property\n    def __eq__(self):\n        return 'property'\n\nclass Sub(Descriptor):\n    pass\n\nb = Child()\nf = super(Child, b).__eq__\nprint('instance', f.__self__ is b, f(b), f(Parent()) is NotImplemented)\nl = Leaf()\ng = super(Leaf, l).__eq__\nprint('alias', g.__self__ is l, g(l), Alias.__eq__(l, b) is NotImplemented, Alias.__hash__ is None)\nprint('renamed', l.same.__self__ is l, l.same(l), l.same(b) is NotImplemented)\nprint('property', super(Sub, Sub()).__eq__, Sub().__eq__)\n",
    "supzero": "class Parent:\n    pass\n\nclass Child(Parent):\n    @classmethod\n    def get_eq(cls):\n        return super().__eq__\n\n    def get_value(self):\n        return super().__eq__\n\nx = Child()\nprint('zero', Child.get_eq() is object.__eq__, x.get_value().__self__ is x, x.get_value()(x))\n",
    "wrapper": "class Plain:\n    pass\n\nclass Alias:\n    __eq__ = object.__eq__\n\nclass Trap:\n    same = object.__eq__\n    def __eq__(self, other):\n        raise ValueError('called owner equality')\n    def __hash__(self):\n        raise ValueError('called owner hash')\n\nfor cls in (Plain, Alias):\n    x, y = cls(), cls()\n    a, b, c = x.__eq__, x.__eq__, y.__eq__\n    print(cls.__name__, a is b, a == b, a != b, a == c, hash(a) == hash(b), len({a,b,c}), {a: 3}.get(b))\n    print(a(x), a(y) is NotImplemented, a.__objclass__ is object, a.__self__ is x)\nt = Trap()\nf, g = t.same, t.same\nprint('trap', f is g, f == g, hash(f) == hash(g), f(t), f(Trap()) is NotImplemented)\nprint('cache', Plain.__eq__ is object.__eq__, Alias.__eq__ is object.__eq__, t.same == t.same, f != t.__hash__, t.same != object.__eq__)\n",
    "hashprior": "class Parent:\n    pass\n\nclass Child(Parent):\n    @classmethod\n    def get_hash(cls):\n        return super().__hash__\n\nx, y = Child(), Child()\na, b, c = x.__hash__, x.__hash__, y.__hash__\nprint('old-hash-wrapper', a is b, a == b, a != b, a == c, hash(a) == hash(b),len({a,b,c}))\nprint('old-hash-class', Child.get_hash() is object.__hash__)\n",
    "rebind": "class Base:\n    pass\n\nclass Child(Base):\n    pass\n\nclass Stored:\n    pass\n\nx, y = Child(), Child()\nheld = x.__eq__\nBase.__eq__ = lambda self, other: 'hook'\nprint(x.__eq__(y), held(x), held(y) is NotImplemented, Child.__hash__ is object.__hash__)\nBase.__eq__ = object.__eq__\nprint(x.__eq__.__self__ is x, x.__eq__(y) is NotImplemented)\nStored.alias = held\nprint(Stored().alias is held, Stored().alias.__self__ is x)\nChild.__eq__ = None\nprint(x.__eq__ is None, Child.__eq__ is None)\ndel Child.__eq__\ndel Base.__eq__\nprint(x.__eq__.__self__ is x, Child.__eq__ is object.__eq__)\n"
}
EXTRA_EXPECTED = {
    "supcls": "class True True\nalias-class True\n",
    "supins": "instance True True True\nalias True True True True\nrenamed True True True\nproperty property property\n",
    "supzero": "zero True True True\n",
    "wrapper": "Plain False True False False True 2 3\nTrue True True True\nAlias False True False False True 2 3\nTrue True True True\ntrap False True True True True\ncache True True True True True\n",
    "hashprior": "old-hash-wrapper False True False False True 2\nold-hash-class True\n",
    "rebind": "hook True True True\nTrue True\nTrue True\nTrue True\nTrue True\n"
}
CLASS_SUPER_BLOCKED = ('supcls',)
CORRECTED_REQUIRED = ('supzero', 'supins', 'rebind')
WRAPPER_PROMOTION_REQUIRED = ('wrapper',)
OLD_HASH_DIAGNOSTIC = ('hashprior',)
PRESERVED = set('sortedcontainers toml tomli docopt pyfiglet tabulate texttable markdown chardet wcwidth colorama termcolor binaryornot progress'.split())
OTHER = set('six pyparsing attrs networkx python-dateutil click'.split())

def require14(summary, rows):
    if (summary.get('valid') is not True or summary.get('cp_passed') != 20
            or summary.get('denominator') != 20 or len(rows) != 20
            or {x['id'] for x in rows} != PRESERVED | OTHER):
        raise RuntimeError('invalid frozen20 matrix')
    native = {x['id'] for x in rows if x['status'] == 'native'}
    if summary['native'] != len(native) or PRESERVED - native:
        raise RuntimeError(('lost native projects', sorted(PRESERVED - native)))
    return sorted(native - PRESERVED)
