# 3.12 兼容目标：真值回调先于整数时间转换；转换错误不改锁。
from _thread import allocate_lock

class Flag:
    def __bool__(self):
        print("flag")
        return False

class Interval:
    def __index__(self):
        print("timeout")
        return -1

class Trouble:
    def __index__(self):
        raise LookupError("timeout")

lock = allocate_lock()
print(lock.acquire(Flag(), Interval()))
print(lock.acquire([]))
print(lock.release())
try:
    lock.acquire(False, Trouble())
except LookupError as exc:
    print(str(exc), lock.locked())
try:
    lock.acquire(True, None)
except TypeError:
    print("bad timeout", lock.locked())
try:
    lock.acquire(True, 9223372037)
except OverflowError:
    print("overflow", lock.locked())
print(lock.acquire(timeout=3000000), lock.release())
print(lock.acquire(blocking=False, timeout=-1.0), lock.release())
