# CP3.9 没有 add_note；可自行添加普通 __notes__ 属性。
e = ValueError("version")
print("root", hasattr(BaseException, "add_note"))
print("bound", hasattr(e, "add_note"))
try:
    e.add_note("a")
except AttributeError as error:
    print("missing", type(error).__name__, str(error))
else:
    print("added", e.__notes__)
e.__notes__ = ["manual"]
print(e.__notes__)
