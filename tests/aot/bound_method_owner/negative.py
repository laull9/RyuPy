"""真实绑定才授权，类名/函数元数据/属性 getter/继承来的普通字段不冒充方法。"""
class Other:
    __self__="not-bound"
    __func__="user-field"
    def handler(self): return self
class Holder:
    def __init__(self, callback): self.callback=callback
    @property
    def view(self): return self.callback
class method(Other): pass
x=method()
item=Holder(x.handler)
m=item.view
print(x.__self__, x.__func__, m.__self__ is x, m.__func__ is Other.handler, m() is x)
try: print(Other.handler.__self__)
except AttributeError as e: print(str(e))
Other.handler.__self__=x
Other.handler.__func__=23
print(Other.handler.__self__ is x, Other.handler.__func__,m.__self__ is x,m.__func__ is Other.handler)
item.callback=x
print(item.view is x, item.view.__self__, m.__self__ is x)
try: del m.__self__
except AttributeError as e: print(str(e),m.__self__ is x)
