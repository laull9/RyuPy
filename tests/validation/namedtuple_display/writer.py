from typing import NamedTuple


class Text(str):
    pass


class Sink:
    def write(self, value):
        print('write', value is returned, type(value).__name__)


class Row:
    def __str__(self):
        return returned


returned = Text('payload')
row = Row()
print('identity', str(row) is returned)
print(row, file=Sink())
try:
    receiver = row.__str__.__self__
except AttributeError:
    print('receiver unavailable')
else:
    print('receiver', receiver is row)
