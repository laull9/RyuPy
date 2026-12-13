"""独立数据描述符见证。只有显式实例读才调用 getter。"""
from typing import NamedTuple

seen = []
byline = 'A'


class Edition(NamedTuple):
    number: int

    @property
    def __author__(self):
        seen.append(self)
        return byline

    @property
    def __version__(self):
        seen.append(self)
        return self.number

    def __str__(self):
        return self.__author__

    def __repr__(self):
        return 'v' + str(self.__version__)


one = Edition(1)
two = Edition(2)
saved = Edition.__author__
print(saved is Edition.__author__, len(seen), one.number, len(two))
print(str(one), repr(two), seen[0] is one, seen[1] is two)
byline = 'B'
print(one.__author__, two.__version__, saved is Edition.__author__, len(seen))
try:
    two.__author__ = 'bad'
except AttributeError:
    print('read only')
try:
    del one.__version__
except AttributeError:
    print('no delete')
print(len(seen), one.__version__)
