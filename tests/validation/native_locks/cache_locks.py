# 跨版本共有语义：三个独立缓存、异常退出、非阻塞和参数拒绝。
import _thread

first = _thread.allocate_lock()
second = _thread.allocate_lock()
third = _thread.allocate_lock()
print(type(first) is _thread.LockType, isinstance(first, _thread.LockType),
      first.__class__ is _thread.LockType, _thread.LockType.__name__, _thread.LockType.__module__)
print(first is not second, first is not third, second is not third)
print(first.acquire(blocking=False), first.locked(), first.acquire(False))
print(first.acquire(timeout=0), first.acquire(timeout=0.002))
print(second.acquire(0, -1), third.acquire(timeout=1))
print(first.release(), second.release(), third.release())
with first as held:
    print(held is True, first.locked(), first.acquire(False))
print(first.locked())
try:
    with second:
        raise ValueError("keep")
except ValueError as exc:
    print(str(exc), second.locked())
try:
    third.release()
except RuntimeError as exc:
    print(str(exc))
try:
    first.acquire(False, 0)
except ValueError as exc:
    print(str(exc))
try:
    first.acquire(timeout=-2)
except ValueError as exc:
    print(str(exc))
try:
    _thread.LockType()
except TypeError as exc:
    print(str(exc))
print(first.locked(), second.locked(), third.locked())
