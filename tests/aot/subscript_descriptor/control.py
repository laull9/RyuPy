"""普通 list/tuple/dict/str 及无描述符的用户函数读取快路。"""
def access(xs,i):
    return xs[i]
class Regular:
    def __getitem__(self,key):return key+2
print(access([1,2,3],1),access((4,5,6),-1),access({"a":7},"a"),access("hello",2))
print(Regular()[9],access([1,2,3,4],slice(0,4,2)),[0,1,2][-1])
for source,key in (([],3),((1,),5),({"a":1},"b")):
    try: access(source,key)
    except (IndexError,KeyError) as e:print(type(e).__name__)
