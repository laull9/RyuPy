from typing import NamedTuple

events = []
marker = ValueError('kept')


class Text(str):
    def __str__(self):
        raise RuntimeError('double conversion')


canonical = Text('原样')


class Normal(NamedTuple):
    x: int

    def __str__(self):
        events.append('s')
        return canonical

    def __repr__(self):
        events.append('r')
        return canonical


class Record(NamedTuple):
    x: int

    def __repr__(self):
        events.append('show')
        return 'R' + str(self.x)


class Readable(NamedTuple):
    x: int

    def __str__(self):
        return 'S' + str(self.x)


class Wrong(NamedTuple):
    x: int

    def __repr__(self):
        return self.x


class Exceptional(NamedTuple):
    x: int

    def __repr__(self):
        raise marker

    def __str__(self):
        return None


n = Normal(17)
r = Record(18)
s = Readable(19)
print('fresh', events)
print('metadata', type(n) is Normal, type(n).__base__ is tuple, Normal.__orig_bases__[0] is NamedTuple)
print('bound', n.__repr__.__func__ is Normal.__repr__)
print('identity', str(n) is canonical, repr(n) is canonical, format(n) is canonical)
print('target', n, [n], events)
print('base', object.__str__(n) is canonical, Record.__str__ is object.__str__, r.__str__.__self__ is r)
print('display', str(r), repr(r), r.__str__(), str(s), repr(s))
print('order', events)
w = Wrong(11)
print('direct', w.__repr__(), w.__str__(), object.__str__(w))
for op in (str, repr, format):
    try:
        op(w)
    except TypeError as exc:
        print('bad', str(exc))
try:
    str(Exceptional(20))
except TypeError as exc:
    print('none', str(exc))
try:
    repr(Exceptional(20))
except ValueError as exc:
    print('marker', exc is marker)
