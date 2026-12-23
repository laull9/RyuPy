# 只有显式编译点得到代码权限；即使运行期计算出相同原文，也不能查表借用。
def late(f,s,file,mode):
    return f(s,file,mode)
def run(f,code,g):
    return f(code,g)
one=compile("x=11","fixed.py","exec")
g={}
exec(one,g)
for mode in ["exec","eval","single"]:
    try:
        late(compile,"x="+"11","fixed.py",mode)
    except NotImplementedError:
        print("refuse",mode)
try:
    run(exec,"x="+"11",g)
except NotImplementedError:
    print("runtime",g["x"])
