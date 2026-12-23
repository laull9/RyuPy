"""仍拒绝依赖类定义期 __set_name__ 的真实 descriptor，保留旧边界。"""
class Named:
    def __set_name__(self,owner,name):self.name=name
    def __get__(self,receiver,owner):return lambda:4
class Cursor:__next__=Named()
print(next(Cursor()))
