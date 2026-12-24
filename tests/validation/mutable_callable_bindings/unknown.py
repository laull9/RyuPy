import callback_subject as m
def replacement(value):
    return ("new", value)
def opaque():
    return [m][0]
def writer(receiver):
    setattr(receiver,"stable",replacement)
before=m.stable
# receiver来自未证容器/实际调用；不能仅凭返回值或名字把隐藏写入当已认证。
try:
    writer(opaque())
except NotImplementedError:
    print("unknown cold refusal",m.stable is before,m.inside_stable(5))
else:
    print("unknown accepted",m.stable is replacement,m.inside_stable(5))
# 对同一真实模块的另一已知槽，仍需独立动态路径。
m.target=replacement
print("known",m.invoke(lambda: 5))
