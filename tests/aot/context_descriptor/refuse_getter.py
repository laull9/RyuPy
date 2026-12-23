"""需要未支持的 getter 描述符类型也不得偷用其底层函数。"""
class CallableGetter:
    def __call__(self,descriptor,receiver,owner):
        return lambda *args:None
class Exotic:
    __get__=CallableGetter()
class Unsafe:
    __enter__=Exotic()
    __exit__=Exotic()
with Unsafe():print("CP callable getter")
