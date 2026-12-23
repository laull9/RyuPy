"""已逃逸方法的 super 必须按原声明类与当下首参工作，而不是调用时寄存的类或接收者。"""
class Root:
    def find(self): return "root", self.label
class Middle(Root):
    def find(self): return "middle", self.label
    def follow(self): return super().find()
    def swap(self, alternate):
        self = alternate
        return super().find()
class Leaf(Middle):
    def find(self): return "leaf", self.label
class Stranger:
    def find(self): return "unknown"
def invoke(f,*args,**kwargs):
    try: return f(*args,**kwargs)
    except (TypeError,RuntimeError,AttributeError,NotImplementedError) as e:
        return type(e).__name__,str(e)
a,b=Leaf(),Leaf()
a.label,b.label="a","b"
original=Middle.follow
Leaf.copied=original
s=Stranger()
print("bound",invoke(a.follow),invoke(a.copied))
print("escaped",invoke(original,a),invoke(original,self=b),invoke(original,s))
print("live",invoke(a.swap,b),invoke(a.swap,s))
saved=a.copied
Leaf.copied=Leaf.find
print("late",invoke(saved),invoke(a.copied))
