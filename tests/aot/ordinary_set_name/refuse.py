# 未证任意 callable 作为 __set_name__，不得扩大真实编译函数 hook 合同。
events=[]
class Callable:
    def __call__(self,owner,name):
        events.append((owner.__name__,name))
class Descriptor:
    __set_name__=Callable()
class Owner:
    value=Descriptor()
print(events)
