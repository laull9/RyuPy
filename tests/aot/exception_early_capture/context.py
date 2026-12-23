# 实际冷查找失败的异常身份、当前处理上下文和调用失败不重复执行。
events=[]
class QueryError(ValueError):
    def invoke(self, value):
        events.append(("invoke", value))
        raise marker
marker=LookupError("marked")
current=RuntimeError("active")
e=QueryError("owner")
def arg():
    events.append("arg")
    return 9
try:
    raise current
except RuntimeError:
    try:
        e.missing(arg())
    except AttributeError as missing:
        print("lookup", missing.__context__ is current, missing.__traceback__ is not None, events)
    events.clear()
    try:
        e.invoke(arg())
    except LookupError as caught:
        print("invoke", caught is marker, caught.__context__ is current, caught.__traceback__ is not None, events)
