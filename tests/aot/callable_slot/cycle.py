"""循环调用槽不能耗尽 CLR 栈；捕获后可重绑继续正常调用。不承诺精确的 recursion 阈值。"""
class Pair: pass
a=Pair()
Pair.__call__=a
try: a()
except RecursionError: print("recursive slot")
Pair.__call__=len
print("after", a([1,2,3,4]))
