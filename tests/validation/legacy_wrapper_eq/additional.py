"""Independent CP oracles. Only aliasstate is additionally concatenated with wrapper for AOT."""
CASES = {
    "aliasstate": "class Bag:\n    same = object.__eq__\n    __hash__ = None\n\n    def __eq__(self, other):\n        raise ValueError('receiver eq')\n\nu, v = Bag(), Bag()\nfirst, second, third = u.same, u.same, v.same\nindex = {first: 1, third: 2}\nindex[second] = 3\nprint('index', len(index), index[first], index[third], u.same in index, v.same in index)\nprint('set', len({first, second, third}), second in {first}, first == third)\nprint('tuple', (first,) == (second,), hash((first,)) == hash((second,)), { (first,): 8 }.get((second,)))\nBag.same = None\nprint('held', u.same is None, index[first], first(u), first(v) is NotImplemented)\nBag.same = object.__eq__\nprint('again', u.same is first, u.same == first, hash(u.same) == hash(first), index.get(u.same), Bag.same is object.__eq__)\n",
    "ordinary": "class Normal:\n    def call(self):\n        return 7\n\n    def alt(self):\n        return 8\n\nn, m = Normal(), Normal()\nf, g = n.call, n.call\nprint('normal', f is g, f == g, f != m.call, f != n.alt, hash(f) == hash(g), len({f, g, m.call, n.alt}), {f: 2}.get(g), f())\nprint('mixed', f == n.__eq__, n.__eq__ == f)\n",
    "bare": "z = object()\na, b = z.__eq__, z.__eq__\nprint('bare', a is b, a == b, hash(a) == hash(b), a(z), a(object()) is NotImplemented)\n",
    "generic": "from typing import Generic, TypeVar\n\nT = TypeVar('T')\nclass Box(Generic[T]):\n    same = object.__eq__\n\nx = Box()\na, b = x.same, x.same\nprint('generic', a is b, a == b, hash(a) == hash(b), a(x), a(Box()) is NotImplemented)\n",
    "io": "from typing import TextIO\n\nclass Stream(TextIO):\n    same = object.__eq__\n\nx = Stream()\na, b = x.same, x.same\nprint('io', a is b, a == b, hash(a) == hash(b), a(x), a(Stream()) is NotImplemented)\n"
}
EXPECTED = {
    "aliasstate": "index 2 3 2 True True\nset 2 True False\ntuple True True 8\nheld True 3 True True\nagain False True True 3 True\n",
    "ordinary": "normal False True True True True 3 2 7\nmixed False False\n",
    "bare": "bare False True True True True\n",
    "generic": "generic False True True True True\n",
    "io": "io False True True True True\n"
}
