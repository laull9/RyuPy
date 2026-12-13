# 类后赋值的普通函数在 CPython 接收零个参数；不得把派生类误塞给它。
events = []
sentinel = object()
Child = sentinel

class Base:
    pass

def raw():
    events.append('raw')

Base.__init_subclass__ = raw

try:
    class Child(Base):
        def owner(self):
            return __class__
except NotImplementedError as error:
    assert str(error) == 'class cell definitions with inherited __init_subclass__ hooks are not implemented'
    assert events == [] and Child is sentinel
    print('unsupported late function: old binding')
else:
    assert events == ['raw'] and Child.owner(None) is Child
    print('late function: zero arguments')
