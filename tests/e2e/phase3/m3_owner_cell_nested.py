# 已有捕获不会阻止定义者删除；空槽的读取异常取决于谁读。
def f():
    value = 1
    def inner():
        return value
    del value
    try:
        print(inner())
    except UnboundLocalError:
        print("wrong owner")
    except NameError as error:
        print("nested", str(error))
    try:
        print(value)
    except UnboundLocalError as error:
        print("owner", str(error))
    value = []
    print("same", inner() is value)
    del value
    return inner

escaped = f()
try:
    print(escaped())
except UnboundLocalError:
    print("wrong owner")
except NameError as error:
    print("escaped", str(error))
