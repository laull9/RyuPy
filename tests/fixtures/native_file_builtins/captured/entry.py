import helper
original = __builtins__
def old_len():
    return len
__builtins__ = {"len": 31}
def new_len():
    return len
print(old_len() is original.len, new_len() is original.len)
print(helper.call(old_len) is original.len, helper.call(new_len) is original.len)
__builtins__ = original
print(helper.call(old_len) is original.len, helper.call(new_len) is original.len)
