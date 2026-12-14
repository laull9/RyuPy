class Crossing(object):
    same = object.__eq__

    def forward(self, other):
        visits.append(self)
        return super().__eq__(other)


visits = []
x, y = Crossing(), Crossing()
a, alias, other = x.__eq__, x.same, y.__eq__
assert alias.__self__ is x and Crossing.same is object.__eq__
assert a is not alias and a == alias and a != other
assert a(x) is True and alias(y) is NotImplemented
print('foreign', a == alias, hash(a) == hash(alias), {a: 17}.get(alias) == 17)
assert x.forward(x) is True and x.forward(y) is NotImplemented
try:
    a()
except TypeError:
    pass
else:
    raise AssertionError('wrong arity')
ok = x.forward(x)
assert visits == [x, x, x]
print('forward', len(visits), ok)


class Local:
    pass


x, y = Local(), Local()
a, same, other = x.__eq__, x.__eq__, y.__eq__
d = {a: 7, other: 11}
assert d.get(same) == 7
d[same] = 13
print('local', d[a], d[other], len(d), hash(a) == hash(same))
