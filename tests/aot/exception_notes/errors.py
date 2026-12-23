# 根描述符、保存方法和非法存储的绑定顺序；错误必须不改原异常。
e = RuntimeError("original")
bound = e.add_note
root = BaseException.add_note

def call(cb, *args, **kw):
    try:
        cb(*args, **kw)
    except TypeError as error:
        print(str(error), hasattr(e, "__notes__"))

call(bound)
call(bound, 1)
call(bound, "one", "two")
call(bound, 1, 2, bogus="x")
call(root)
call(root, note="x")
call(root, None, "x")
call(root, e)
call(root, e, 1)
call(root, e, "a", "b")
call(root, e, note="x")
for value in (None, 7, "fake"):
    e.__notes__ = value
    call(bound, 3)
    call(bound, "ok")
    print("unchanged", e.__notes__ is value)
del e.__notes__
try:
    del e.__notes__
except AttributeError as err:
    print("delete", str(err))
bound("good")
print("recovered", e.__notes__)
