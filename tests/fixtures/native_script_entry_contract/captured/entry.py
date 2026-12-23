import sys
import helper
def load():
    return globals()
ns = load()
canonical = ns["__builtins__"]
print(canonical is sys.modules["builtins"])
def old_len():
    return len
ns["__builtins__"] = {"len": 31}
def new_len():
    return len
print(old_len() is canonical.len, new_len() is canonical.len)
print(helper.call(old_len) is canonical.len, helper.call(new_len) is canonical.len)
ns["__builtins__"] = canonical
print(helper.call(old_len) is canonical.len, helper.call(new_len) is canonical.len)
