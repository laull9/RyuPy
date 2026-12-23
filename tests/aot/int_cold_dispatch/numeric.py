"""真实被动单基类与普通精确值共用数值计算，不劫持任意反射方法。"""
class Level(int): pass
class Count(int): pass
a=Level(29)
b=Count(6)
for x,y in ((a,b),(a,6),(29,b),(a,True),(True,b),(a,6.0),(29.0,b),(29,6)):
    print(x+y,x-y,x*y,x//y,x%y,x/y,x<y,x==y,x!=y,x>=y)
    print(type(x+y).__name__,type(x*y).__name__)
print(a&b,a|b,a^b,a<<b,a>>b,a**b,+a,-a,~a,not Level(0))
print(2+Count(5),2*Level(4),Level(17)+2.5,2.5-Level(17))
print(Level(29)+complex(0.5,2),complex(0.5,2)-Count(6.0))
keys={a:"first",29:"replaced",b:"last"}
print(len(keys),next(iter(keys)) is a,keys[Level(29)])
print(hash(Level(-1)),hash(Level(2**80)),hash(Count(29))==hash(29))
for p,q in ((Level(7),Count(8)),(Level(7),8),(7,Count(8)),(7,8)):
    print((p,)<(q,),[p]<[q],(p,)==(q,),p>q)
print(Level(2**90)+1,~Count(-2**90),type(-Level(2**90)) is int)
def typed(value:int)->int:
    return value+3
print(typed(Level(15)),typed(15),type(typed(Level(15))) is int)
