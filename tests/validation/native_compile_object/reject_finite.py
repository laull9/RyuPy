# 只要有一个叶未知就不能为整个表达式签发权限。实参仍正常求值，替代 callable 可用。
def conditional(factory, flag, unknown):
    return factory("v=1" if flag else unknown,"proved.py","exec")
def evaluated(factory,n):
    return factory(f"v={n}","proved.py","exec")
def known():
    return compile("v=1","proved.py","exec")
def permitted_replacement(text,name,mode):
    return (text,name,mode)
proof_control={}
exec(known(),proof_control)
for flag in [True, False]:
    print("replacement",conditional(permitted_replacement,flag,"v=1"))
    try:
        conditional(compile,flag,"v=1")
    except NotImplementedError:
        print("closed",flag,proof_control["v"])
try:
    evaluated(compile,1)
except NotImplementedError:
    print("unproved format")
