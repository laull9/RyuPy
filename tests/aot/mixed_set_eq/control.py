def ordinary(a,b):
    if a<=b: return a<b,a==b
    return a>b,a>=b
print(ordinary(3,4),ordinary(4,3),ordinary("a","b"),ordinary((1,2),(1,3)),ordinary([1],[1,2]))
