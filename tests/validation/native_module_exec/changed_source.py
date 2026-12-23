import history
def held():
    return globals()
d=globals()
history.d=d
d["__builtins__"]={"len":99}
exec("prefix = 11\nselected = len")
