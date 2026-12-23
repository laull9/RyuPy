"""普通混合数值控制与静态/动态 lowering，不以整数布局能力改变 ABI。"""
def total(n: int)->int:
    v=0
    for i in range(n): v+=i*3
    return v
def dynamic(values):
    work=0
    for a,b in values:
        work+=a+b
        if a<b: work-=1
        if a==b: work+=2
        work+=-a
    return work
print(total(1000),dynamic([(1,2),(3,3),(3.0,2.0),(-4,8)]))
print((1,2)<(1,3),[1,2]==[1,2],hash(4)==hash(4.0),bool(0),bool(-7))
