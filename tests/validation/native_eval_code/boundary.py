# 授权在启动时按实际产物一次发布；后续删键不可自动恢复，原先取得的 callable 则继续可用。
import builder
p=builder.token_plan()
g={"__builtins__":{"token":18}}
d={}
exec("pass",d)
built=d["__builtins__"]
op=eval
del built["eval"]
try:
    try:
        eval(p,g)
    except NameError:
        print("deleted", "eval" in built)
    print("retained",op(p,g) is None,g["value"],"eval" in built)
finally:
    built["eval"]=op
def substituted(eval):
    return eval("never compiled",g)
def stub(text,ns):
    return (text,ns is g)
print("shadow",substituted(stub))
# 非代码对象既不应触碰未知用户属性，也不能为这个未执行的调用注入 builtins。
original={}
try:
    op("''.join(())",original)
except NotImplementedError:
    print("text untouched","__builtins__" in original)
