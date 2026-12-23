"""已重绑的基名不可取得固定类声明证明；保留既有动态基路径。"""
class A:
    def item(self): return "original"
class B:
    def item(self): return "replacement"
A=B
class Child(A):
    def call(self): return super().item()
x=Child()
print(x.call())
func=Child.call
try: print(func(x))
except Exception as e: print(type(e).__name__)
