# 实验不在端点按类或用例选实现：调用者可以在导入前装上真实序列。
import source
log = []
class Ordered:
    def __getitem__(self, index):
        log.append(index)
        if index == 0:
            return 'x'
        if index == 1:
            source.later = 77
            source.__all__ = []
            return 'later'
        raise IndexError('done')
    def __iter__(self):
        raise RuntimeError('must not iterate')
    def __len__(self):
        raise RuntimeError('must not measure')
kind = input()
objects = {'string': '𐐀x', 'broken-string': 'x空', 'empty-string': '',
           'bytes': b'x', 'empty-bytes': b'', 'bytearray': bytearray(b'x'),
           'empty-bytearray': bytearray(), 'range': range(4), 'empty-range': range(0),
           'mapping': {}, 'none': None, 'int': 42, 'float': 0.5, 'bool': True,
           'set': set(), 'frozenset': frozenset(), 'indexed': Ordered()}
source.__all__ = objects[kind]
try:
    import owner
except (TypeError, AttributeError) as error:
    print(type(error).__name__, str(error))
else:
    print(getattr(owner,'x',None),getattr(owner,'𐐀',None),getattr(owner,'later',None),log)
