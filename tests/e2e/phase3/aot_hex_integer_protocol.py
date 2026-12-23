# 位置参数、类型级整数槽和二幂进制；同时核对内建的一等值与遮蔽恢复。
import warnings

saved = hex
print('builtin', saved is hex, saved.__name__)
for value in (+0, -0, False, True, 10, -15, 16, -255, 9223372036854775807, -9223372036854775808):
    print('direct', repr(value), hex(value))
for bits in (63, 64, 65, 127, 128, 255, 4096, 15001):
    for sign in (1, -1):
        value = sign * ((1 << bits) + 0xabcdef)
        text = hex(value)
        print(bits, sign, len(text), text[:14], text[-14:], int(text, 16) == value)

class Operand:
    def __init__(self, value):
        self.calls = 0
        self.value = value

    def __index__(self):
        self.calls += 1
        return self.value

    def __int__(self):
        raise RuntimeError('wrong conversion')

    def __format__(self, spec):
        raise RuntimeError('wrong format')

class Inherited(Operand):
    pass

x = Inherited(-((1 << 131) + 17))
x.__index__ = lambda: 2
for args, kwargs in [((), {}), ((x, x), {}), ((), {'number': x}), ((x,), {'number': x})]:
    try:
        hex(*args, **kwargs)
    except TypeError as error:
        print('binding', str(error), x.calls)
print('slot', hex(x), x.calls)

class IntOnly:
    def __int__(self):
        raise RuntimeError('wrong conversion')

class Missing:
    __index__ = None

bad = Operand('bad')
for value in (None, '12', 1.0, -0.0, [], IntOnly(), Missing(), bad):
    try:
        print(hex(value))
    except TypeError as error:
        print('invalid', str(error))
print('bad-result calls', bad.calls)

marker = ValueError('index body')

class Failed:
    def __index__(self):
        raise marker

try:
    hex(Failed())
except ValueError as error:
    print('same-error', error is marker)

for action in ['ignore', 'always', 'error']:
    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter(action)
        x = Operand(True)
        try:
            print('strict-subclass', action, hex(x))
        except DeprecationWarning as error:
            print('warning-error', str(error))
        print('direct-bool', hex(True), x.calls, len(records))
        if records:
            print(records[0].category.__name__, str(records[0].message))

# 不对比不同进程分配的身份值，只检查相同对象在同次调用中的文本。
item = []
print(hex(id(item))[-4:].upper() == format(id(item), '#x')[-4:].upper())
hex = lambda x: 'shadow'
print(hex(255), saved(255))
del hex
print(saved is hex, hex(255))
