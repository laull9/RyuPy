# 先看旧绑定，再发布结果；短路、空迭代及右侧失败都不提前写。
slot = 12

def read():
    return slot

print(slot, (slot := []), read() is slot)
print((slot := None) is None, read() is None)
print([(slot := x) for x in []], read() is None)
try:
    print([(slot := 6 // x) for x in [1, 3, 0]])
except ZeroDivisionError:
    print("kept", slot, read())
del slot
try:
    print(read())
except NameError:
    print("deleted")

try:
    import fixtures.named_values as source
except ValueError:
    print("retry")
import fixtures.named_values as source
from fixtures.named_values import cfg as old
print(old is source.cfg, source.read() is old)
source.cfg = []
print(old, source.read() is source.cfg)
import fixtures.named_values as again
print(again is source, again.cfg is source.cfg)
try:
    print(source.delayed)
except AttributeError:
    print("absent")
