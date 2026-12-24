# gcd/lcm 采用任意精度整数和真实类型级索引协议，不转float。
import math
a=2**100
def normalize(n,d):
    factor=math.gcd(n,d)
    if d<0: factor=-factor
    return (n//factor,d//factor)
try:
    g=math.gcd
    print("gcd",g(),g(-12),g(0,0),g(-12,18),g(0,-9,15),g(a*15,a*21),g(-(2**63),0),g(True,False),type(g(True)) is int)
    print("normalized",[normalize(n,d) for n,d in ((48,-32),(0,9),(a*45,a*30),(-17,5))])
except AttributeError:
    print("gcd missing")
try:
    l=math.lcm
    print("lcm",l(),l(-12),l(0,0),l(-12,18),l(0,-9,15),l(a*15,a*21),l(-(2**63),1),l(True,False),type(l(False)) is int)
    periods=[84,36,125,15]
    print("schedule",l(*periods),l(2**70,3**12))
except AttributeError:
    print("lcm missing")
