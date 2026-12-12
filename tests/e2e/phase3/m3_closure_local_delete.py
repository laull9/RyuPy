# 另有捕获时，普通动态局部仍可删除；不删除 cell，也不要求公开 locals()。
def outer(seed, item):
    def inner(value):
        local = value
        del local
        try:
            print(local)
        except UnboundLocalError:
            print("inner empty", seed)
        local = value
        return local

    frame = item
    print(frame)
    del frame
    try:
        del frame
    except UnboundLocalError:
        print("outer empty")
    frame = item
    return inner(frame)

print(outer(12, None))
print(outer(3, {"a": 1}))
