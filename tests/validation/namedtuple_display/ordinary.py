from typing import NamedTuple


class Ordinary:
    def __str__(self):
        return '普通'

    def __repr__(self):
        return 'display'


class Plain(NamedTuple):
    x: int


obj = Ordinary()
plain = Plain(12)
print('ordinary', obj, repr(obj), [obj])
print('plain', plain, repr(plain), [plain])
