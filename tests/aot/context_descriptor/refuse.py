"""需要 class 壳 __set_name__ 生命周期的描述符仍不在同步槽准入范围。"""
class NeedsName:
    def __set_name__(self,owner,name): self.name=name
    def __get__(self,obj,cls): return lambda *args:None
class Unsafe:
    __enter__=NeedsName()
    __exit__=NeedsName()
with Unsafe():print("CP actual name initialization")
